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
# Capture a real pre-meter snapshot on a separate synthetic database.
createdb -T postgres before_meter
psql -Xq -d before_meter -v ON_ERROR_STOP=1 <<'SQL'
\i supabase/migrations/20261218000000_account_isolation.sql
INSERT INTO auth.users(id) VALUES ('10000000-0000-4000-8000-000000000001');
INSERT INTO contents(owner_id,title,source_type,raw_text)
VALUES ('10000000-0000-4000-8000-000000000001','Before meter','pdf','Synthetic');
SQL
pg_dump -Fc -f before.dump before_meter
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
createdb rollback_check
pg_restore --exit-on-error --single-transaction -d rollback_check before.dump
psql -XAtq -d rollback_check -v ON_ERROR_STOP=1 <<'SQL' | grep -qx t
SELECT to_regnamespace('study_usage') IS NULL
   AND (SELECT count(*) FROM public.contents WHERE title='Before meter') = 1
   AND (SELECT relrowsecurity FROM pg_class WHERE oid='public.contents'::regclass);
SQL
echo 'Rollback target restored the pre-meter lesson and RLS without the quota schema'
psql -Xq -v ON_ERROR_STOP=1 <<'SQL'
CREATE ROLE api_meter LOGIN NOINHERIT;
GRANT study_meter TO api_meter;
CREATE DATABASE replacement TEMPLATE postgres;
SQL

export PGRST_SERVER_HOST=127.0.0.1 PGRST_SERVER_PORT=3000 PGRST_DB_ANON_ROLE=anon
export PGRST_DB_EXTRA_SEARCH_PATH=public,extensions
PGRST_JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export PGRST_JWT_SECRET
start_api() {
    export PGDATABASE="$1"
    export USAGE_DATABASE_URL="postgresql://api_meter@/$1?host=/work"
    export PGRST_DB_URI="postgresql://authenticator@/$1?host=/work"
    postgrest > postgrest.log 2>&1 &
    rest_pid=$!
    trap 'kill "$rest_pid" 2>/dev/null || true; pg_ctl -D data -m fast -w stop >/dev/null' EXIT
    for i in {1..100}; do
        if (: >/dev/tcp/127.0.0.1/3000) 2>/dev/null; then return; fi
        sleep .1
    done
    exit 1
}
stop_api() {
    kill "$rest_pid"
    wait "$rest_pid" || true
    trap 'pg_ctl -D data -m fast -w stop >/dev/null' EXIT
}

if [[ -f staging.py ]]; then
    createdb -T postgres pp_stage
    start_api pp_stage
    python -Bu staging.py
    exit 0
fi

start_api replacement
python -Bu accounts.py first
stop_api
pg_ctl -D data -m fast -l server.log -w restart >/dev/null
start_api replacement
python -Bu accounts.py replay
python -Bu accounts.py new
stop_api
python -Bu ledger.py

start_api postgres
python -Bu accounts.py
psql -Xq -v ON_ERROR_STOP=1 -f storage.sql
echo 'VERIFIED'
