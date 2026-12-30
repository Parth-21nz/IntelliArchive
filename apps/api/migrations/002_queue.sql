-- Supabase Queues uses the established PGMQ extension, with durable visibility timeouts.
CREATE EXTENSION IF NOT EXISTS pgmq CASCADE;
SELECT pgmq.create('intelliarchive_documents');
SET LOCAL search_path = intelliarchive, extensions, public;

CREATE FUNCTION enqueue_document(target_id text) RETURNS void LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, intelliarchive AS $$
DECLARE doc documents%ROWTYPE; message_id bigint;
BEGIN
 SELECT * INTO doc FROM documents WHERE id = target_id FOR UPDATE;
 IF NOT FOUND OR doc.owner IS DISTINCT FROM current_owner() OR doc.status <> 'queued' THEN
   RAISE EXCEPTION 'Unauthorized or unavailable document' USING ERRCODE = '42501';
 END IF;
 IF doc.queue_message_id IS NOT NULL THEN
   PERFORM pgmq.delete('intelliarchive_documents', doc.queue_message_id);
 END IF;
 SELECT pgmq.send('intelliarchive_documents', jsonb_build_object('document_id', doc.id, 'owner', doc.owner)) INTO message_id;
 UPDATE documents SET queue_message_id = message_id WHERE id = doc.id;
END $$;

CREATE FUNCTION next_document_job() RETURNS TABLE(msg_id bigint, read_ct integer, message jsonb)
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
 SELECT q.msg_id, q.read_ct, q.message FROM pgmq.read('intelliarchive_documents', 120, 1) q
$$;
CREATE FUNCTION touch_document_job(message_id bigint, seconds integer DEFAULT 120) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN PERFORM pgmq.set_vt('intelliarchive_documents', message_id, greatest(1, least(seconds, 3600))); END $$;
CREATE FUNCTION finish_document_job(message_id bigint, archive_message boolean DEFAULT false) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
BEGIN
 IF archive_message THEN PERFORM pgmq.archive('intelliarchive_documents', message_id);
 ELSE PERFORM pgmq.delete('intelliarchive_documents', message_id); END IF;
END $$;

REVOKE ALL ON FUNCTION enqueue_document(text), next_document_job(), touch_document_job(bigint,integer), finish_document_job(bigint,boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION enqueue_document(text) TO intelliarchive_api;
GRANT EXECUTE ON FUNCTION next_document_job(), touch_document_job(bigint,integer), finish_document_job(bigint,boolean) TO intelliarchive_worker;
