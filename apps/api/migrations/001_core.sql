-- A dedicated schema avoids collisions with other Supabase applications.
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
-- IF NOT EXISTS preserves an existing installation, including Supabase's public
-- schema. Resolve vector types/operators in either supported location without
-- relocating a shared extension.
CREATE SCHEMA IF NOT EXISTS intelliarchive;
SET LOCAL search_path = intelliarchive, extensions, public;

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'intelliarchive_api') THEN
    CREATE ROLE intelliarchive_api NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'intelliarchive_worker') THEN
    CREATE ROLE intelliarchive_worker NOLOGIN;
  END IF;
END $$;
DO $$ BEGIN
 EXECUTE format('GRANT intelliarchive_api, intelliarchive_worker TO %I', current_user);
END $$;

CREATE TABLE workspaces (
 id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{32}$'), token_hash text UNIQUE,
 created_at double precision NOT NULL
);
CREATE TABLE subjects (
 id text PRIMARY KEY, owner text NOT NULL REFERENCES workspaces(id), name text NOT NULL,
 UNIQUE(owner, name), UNIQUE(owner, id)
);
CREATE TABLE documents (
 id text PRIMARY KEY, owner text NOT NULL REFERENCES workspaces(id), subject_id text NOT NULL,
 name text NOT NULL, file_type text NOT NULL CHECK (file_type IN ('pdf','txt','md')),
 content_hash text NOT NULL, size integer NOT NULL CHECK (size > 0 AND size <= 10485760),
 status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','processing','ready','failed')),
 error text, pages integer NOT NULL DEFAULT 0, chunk_count integer NOT NULL DEFAULT 0,
 created_at double precision NOT NULL, attempts integer NOT NULL DEFAULT 0,
 lease_until double precision, job_token text, embedding_model text, queue_message_id bigint,
 UNIQUE(owner, subject_id, content_hash),
 FOREIGN KEY(owner, subject_id) REFERENCES subjects(owner, id)
);
CREATE TABLE pages (
 document_id text NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 page integer NOT NULL CHECK (page > 0), text text NOT NULL, PRIMARY KEY(document_id, page)
);
CREATE TABLE chunks (
 id text PRIMARY KEY, document_id text NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 page integer NOT NULL CHECK (page > 0), position integer NOT NULL, text text NOT NULL,
 embedding text, embedding_vector vector(768),
 search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);
CREATE TABLE conversations (
 id text PRIMARY KEY, owner text NOT NULL REFERENCES workspaces(id), subject_id text,
 title text NOT NULL, created_at double precision NOT NULL,
 FOREIGN KEY(owner, subject_id) REFERENCES subjects(owner, id)
);
CREATE TABLE messages (
 id text PRIMARY KEY, conversation_id text NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 role text NOT NULL CHECK (role IN ('user','assistant')), content text NOT NULL,
 sources text NOT NULL DEFAULT '[]', provider text, model text, latency_ms integer,
 created_at double precision NOT NULL
);
CREATE TABLE rate_events (owner text NOT NULL REFERENCES workspaces(id), action text NOT NULL, created_at double precision NOT NULL);
CREATE TABLE file_cleanup (
 owner text NOT NULL REFERENCES workspaces(id), document_id text NOT NULL,
 attempts integer NOT NULL DEFAULT 0, retry_at double precision NOT NULL DEFAULT 0,
 PRIMARY KEY(owner, document_id)
);
CREATE TABLE intelliarchive_migrations (version text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now());

CREATE INDEX documents_owner ON documents(owner, subject_id, status);
CREATE INDEX chunks_document ON chunks(document_id);
CREATE INDEX messages_conversation ON messages(conversation_id, created_at);
CREATE INDEX rate_lookup ON rate_events(owner, action, created_at);
CREATE INDEX chunks_keywords ON chunks USING gin(search_vector);
CREATE INDEX chunks_semantic ON chunks USING hnsw(embedding_vector vector_cosine_ops);

CREATE FUNCTION sync_chunk_vector() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, intelliarchive, extensions, public AS $$
BEGIN
 NEW.embedding_vector := CASE WHEN NEW.embedding IS NULL THEN NULL ELSE NEW.embedding::vector(768) END;
 RETURN NEW;
END $$;
CREATE TRIGGER chunks_sync_vector BEFORE INSERT OR UPDATE OF embedding ON chunks
FOR EACH ROW EXECUTE FUNCTION sync_chunk_vector();

CREATE FUNCTION current_owner() RETURNS text LANGUAGE sql STABLE
SET search_path = pg_catalog AS $$ SELECT nullif(current_setting('app.owner_id', true), '') $$;
REVOKE ALL ON FUNCTION current_owner() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION current_owner() TO intelliarchive_api, intelliarchive_worker;
GRANT USAGE ON SCHEMA intelliarchive, extensions, public TO intelliarchive_api, intelliarchive_worker;
GRANT SELECT, INSERT, UPDATE, DELETE ON workspaces, subjects, documents, pages, chunks, conversations, messages, rate_events, file_cleanup TO intelliarchive_api;
GRANT SELECT ON intelliarchive_migrations TO intelliarchive_api, intelliarchive_worker;
GRANT SELECT, UPDATE ON documents TO intelliarchive_worker;
GRANT SELECT, INSERT, UPDATE, DELETE ON pages, chunks, file_cleanup TO intelliarchive_worker;

ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
CREATE POLICY workspace_owner ON workspaces TO intelliarchive_api USING (id = current_owner()) WITH CHECK (id = current_owner());

DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['subjects','documents','conversations','rate_events','file_cleanup'] LOOP
   EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
   EXECUTE format('CREATE POLICY account_owner ON %I TO intelliarchive_api USING (owner = current_owner()) WITH CHECK (owner = current_owner())', t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['pages','chunks'] LOOP
   EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
   EXECUTE format('CREATE POLICY source_owner ON %I TO intelliarchive_api USING (EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id AND d.owner = current_owner())) WITH CHECK (EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id AND d.owner = current_owner()))', t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['documents','pages','chunks','file_cleanup'] LOOP
   EXECUTE format('CREATE POLICY background_worker ON %I TO intelliarchive_worker USING (true) WITH CHECK (true)', t);
 END LOOP;
END $$;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
CREATE POLICY message_owner ON messages TO intelliarchive_api
 USING (EXISTS (SELECT 1 FROM conversations c WHERE c.id = conversation_id AND c.owner = current_owner()))
 WITH CHECK (EXISTS (SELECT 1 FROM conversations c WHERE c.id = conversation_id AND c.owner = current_owner()));

-- Neither anon nor authenticated receives direct table grants. The backend verifies
-- the JWT, switches to intelliarchive_api, and sets the transaction-scoped owner.
REVOKE ALL ON SCHEMA intelliarchive FROM PUBLIC;
