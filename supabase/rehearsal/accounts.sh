set -euo pipefail
umask 077
[[ "$PWD" == /work && -f /.dockerenv && ! -e .env && ! -e /var/run/docker.sock ]]
[[ "$(ls /sys/class/net)" == lo ]]
export PGHOST=/work PGUSER=postgres PGDATABASE=postgres
initdb -U postgres -D data --no-locale -E UTF8 -A trust >/dev/null
pg_ctl -D data -l server.log -o "-k /work -c listen_addresses=''" -w start >/dev/null
trap 'pg_ctl -D data -m fast -w stop >/dev/null' EXIT
psql -Xq -v ON_ERROR_STOP=1 <<'SQL'
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE ROLE authenticator LOGIN NOINHERIT;
CREATE ROLE supabase_admin NOLOGIN;
GRANT anon, authenticated TO authenticator;
CREATE SCHEMA extensions;
CREATE EXTENSION "uuid-ossp" WITH SCHEMA extensions;
SET search_path = public, extensions;
\i /docker-entrypoint-initdb.d/init-scripts/00000000000001-auth-schema.sql
\i /docker-entrypoint-initdb.d/init-scripts/00000000000002-storage-schema.sql
CREATE OR REPLACE FUNCTION auth.jwt() RETURNS jsonb LANGUAGE sql STABLE AS $$
    SELECT nullif(current_setting('request.jwt.claims', true), '')::jsonb
$$;
CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
    SELECT (auth.jwt()->>'sub')::uuid
$$;
CREATE TABLE storage.buckets (id text PRIMARY KEY, name text, public boolean, file_size_limit bigint);
CREATE TABLE storage.objects (bucket_id text REFERENCES storage.buckets(id), name text, PRIMARY KEY(bucket_id,name));
ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;
ALTER TABLE storage.buckets ENABLE ROW LEVEL SECURITY;
SQL
target="postgresql://postgres@127.0.0.1:5432/postgres?host=%2Fwork&sslmode=disable"
supabase db reset --remote="$target" --no-seed --yes > reset.log 2>&1 || {
    grep -Eo '([A-Za-z]+Error|ECONNREFUSED|ENOENT|[A-Z0-9]{5}: [a-z ]+)' reset.log | head -5
    exit 1
}
psql -XAtq -v ON_ERROR_STOP=1 <<'SQL' | grep -qx t
SELECT NOT EXISTS (SELECT FROM public.contents) AND NOT EXISTS (SELECT FROM storage.objects)
   AND NOT EXISTS (SELECT FROM auth.users)
   AND NOT EXISTS (SELECT FROM supabase_migrations.schema_migrations WHERE version ~ '^2026121[67]')
   AND (SELECT NOT public FROM storage.buckets WHERE id='materials');
SQL
echo 'Fresh CLI reset: empty library, accounts and objects, private bucket'
export PGRST_DB_URI="postgresql://authenticator@/postgres?host=/work"
export PGRST_SERVER_HOST=127.0.0.1 PGRST_SERVER_PORT=3000 PGRST_DB_ANON_ROLE=anon
export PGRST_DB_EXTRA_SEARCH_PATH=public,extensions
PGRST_JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export PGRST_JWT_SECRET
postgrest > postgrest.log 2>&1 &
rest_pid=$!
trap 'kill "$rest_pid" 2>/dev/null || true; pg_ctl -D data -m fast -w stop >/dev/null' EXIT
python -Bu accounts.py
psql -Xq -v ON_ERROR_STOP=1 -f storage.sql
echo 'VERIFIED'
