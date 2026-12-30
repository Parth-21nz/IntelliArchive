-- Run once in the Supabase SQL editor AFTER applying app migrations.
-- Replace both placeholders locally with different strong random passwords.
-- Never save the edited copy in Git. These logins cannot create roles or bypass RLS.
CREATE ROLE intelliarchive_api_login LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD 'REPLACE_WITH_API_PASSWORD';
CREATE ROLE intelliarchive_worker_login LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD 'REPLACE_WITH_WORKER_PASSWORD';
GRANT intelliarchive_api TO intelliarchive_api_login;
GRANT intelliarchive_worker TO intelliarchive_worker_login;
-- Do not grant either login the other role. The application explicitly SET LOCAL ROLEs.
