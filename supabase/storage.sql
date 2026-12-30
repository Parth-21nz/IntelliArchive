-- Run after creating the Supabase project. Originals are never in a public bucket.
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES ('notes', 'notes', false, 10485760, ARRAY['application/pdf','text/plain','text/markdown'])
ON CONFLICT (id) DO UPDATE SET public=false, file_size_limit=excluded.file_size_limit, allowed_mime_types=excluded.allowed_mime_types;

DROP POLICY IF EXISTS "IntelliArchive owners can read originals" ON storage.objects;
CREATE POLICY "IntelliArchive owners can read originals" ON storage.objects
FOR SELECT TO authenticated USING (
 bucket_id = 'notes' AND (storage.foldername(name))[1] = replace(auth.uid()::text, '-', '')
);
-- Browser clients do not receive upload/delete policies. Backend validation and
-- quotas precede privileged storage writes; the worker also keeps ownership checks.
