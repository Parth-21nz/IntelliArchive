SET LOCAL search_path = intelliarchive, pg_catalog;

-- Only authenticated ciphertext is persisted. The encryption key is held by the
-- application services, outside PostgreSQL and source control.
CREATE TABLE provider_credentials (
 owner text NOT NULL REFERENCES workspaces(id), provider text NOT NULL,
 ciphertext text NOT NULL, model text NOT NULL, last_four text NOT NULL CHECK (length(last_four)=4),
 updated_at double precision NOT NULL, PRIMARY KEY(owner, provider)
);
CREATE TABLE demo_usage (
 owner text NOT NULL REFERENCES workspaces(id), day text NOT NULL,
 questions integer NOT NULL DEFAULT 0 CHECK (questions >= 0), PRIMARY KEY(owner, day)
);

ALTER TABLE provider_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE demo_usage ENABLE ROW LEVEL SECURITY;
CREATE POLICY credential_owner ON provider_credentials TO intelliarchive_api
 USING (owner=current_owner()) WITH CHECK (owner=current_owner());
CREATE POLICY demo_owner ON demo_usage TO intelliarchive_api
 USING (owner=current_owner()) WITH CHECK (owner=current_owner());
-- Background ingestion only needs keys for the supported remote embedding APIs.
CREATE POLICY embedding_worker ON provider_credentials FOR SELECT TO intelliarchive_worker
 USING (provider IN ('gemini','openai'));
GRANT SELECT,INSERT,UPDATE,DELETE ON provider_credentials,demo_usage TO intelliarchive_api;
GRANT SELECT ON provider_credentials TO intelliarchive_worker;
