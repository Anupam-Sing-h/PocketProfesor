set -euo pipefail
umask 077
[[ -f /.dockerenv && ! -e /var/run/docker.sock && "$(ls /sys/class/net)" == lo ]]
export PGHOST="$PWD" PGUSER=postgres PGDATABASE=postgres
initdb -U postgres -D data --no-locale -E UTF8 -A trust >/dev/null
pg_ctl -D data -l server.log -o "-k $PGHOST -c listen_addresses=''" -w start >/dev/null
trap 'pg_ctl -D data -m fast -w stop >/dev/null' EXIT

psql -Xq -v ON_ERROR_STOP=1 -f accounts-init.sql
psql -Xq -v ON_ERROR_STOP=1 -f supabase/migrations/20261218000000_account_isolation.sql
psql -X -v ON_ERROR_STOP=1 <<'SQL'
DO $$
DECLARE
    embedding extensions.vector(768) := array_fill(1::real, ARRAY[768]);
BEGIN
    IF current_setting('server_version_num') <> '170012' OR NOT EXISTS (
        SELECT FROM pg_extension WHERE extname = 'vector' AND extversion = '0.8.2'
            AND extnamespace = 'extensions'::regnamespace
    ) THEN
        RAISE EXCEPTION 'Expected PostgreSQL 17.12 and pgvector 0.8.2 in extensions';
    END IF;
    IF EXISTS (SELECT FROM storage.buckets) THEN
        RAISE EXCEPTION 'Account migration created a Storage bucket outside the API';
    END IF;
    IF (embedding OPERATOR(extensions.<=>) embedding) IS DISTINCT FROM 0::double precision THEN
        RAISE EXCEPTION 'Expected zero cosine distance between identical 768-dimensional vectors';
    END IF;
END $$;
SELECT current_setting('server_version') AS postgres_version, extversion AS pgvector_version
FROM pg_extension WHERE extname = 'vector';
SQL
echo 'No bucket created by SQL; identical 768-dimensional vectors returned zero cosine distance'

psql -Xq -v ON_ERROR_STOP=1 -f materials-fixture.sql
psql -Xq -v ON_ERROR_STOP=1 <<'SQL'
INSERT INTO auth.users(id) VALUES ('10000000-0000-4000-8000-000000000001');
INSERT INTO public.contents(owner_id, title, source_type, raw_text)
VALUES ('10000000-0000-4000-8000-000000000001', 'Before meter', 'pdf', 'Synthetic');
SQL
pg_dump -Fc -f before-meter.dump

psql -Xq -v ON_ERROR_STOP=1 -c 'CREATE SCHEMA study_usage'
if psql -Xq -v ON_ERROR_STOP=1 -f supabase/migrations/20261220000000_usage.sql > rejected.log 2>&1; then
    echo 'Meter migration accepted a pre-existing study_usage schema' >&2
    exit 1
fi
grep -F 'schema "study_usage" already exists' rejected.log
psql -XAtq -v ON_ERROR_STOP=1 -c "SELECT to_regrole('study_meter') IS NULL" | grep -qx t
psql -Xq -v ON_ERROR_STOP=1 -c 'DROP SCHEMA study_usage'
echo 'Failed meter migration rolled back role creation'

psql -Xq -v ON_ERROR_STOP=1 -f supabase/migrations/20261220000000_usage.sql
psql -Xq -v ON_ERROR_STOP=1 <<'SQL'
CREATE ROLE api_meter LOGIN NOINHERIT;
GRANT study_meter TO api_meter;
SQL
psql -Xq -v ON_ERROR_STOP=1 -U api_meter <<'SQL'
BEGIN;
SET LOCAL ROLE study_meter;
INSERT INTO study_usage.daily_usage (day, owner, jobs, requests, tokens, upload_bytes)
VALUES (current_date, 'synthetic', 1, 1, 0, 0);
COMMIT;
SQL
psql -XAtq -v ON_ERROR_STOP=1 <<'SQL' | grep -qx t
SELECT EXISTS (SELECT FROM study_usage.daily_usage WHERE owner = 'synthetic' AND requests = 1)
    AND NOT has_table_privilege('api_meter', 'study_usage.daily_usage', 'SELECT')
    AND NOT has_table_privilege('study_meter', 'public.contents', 'SELECT');
SQL
echo 'Restricted login committed a ledger row via SET LOCAL ROLE; administrator read it back'

psql -Xq -v ON_ERROR_STOP=1 <<'SQL'
INSERT INTO storage.objects (bucket_id, name)
SELECT 'materials', owner_id::text || '/' || id::text || '/lesson.pdf'
FROM public.contents WHERE title = 'Before meter';
SQL
psql -Xq -v ON_ERROR_STOP=1 -f supabase/migrations/20261221201123_disable_direct_material_reads.sql
psql -Xq -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
SET LOCAL ROLE authenticated;
SET LOCAL request.jwt.claims = '{"sub":"10000000-0000-4000-8000-000000000001"}';
DO $$ BEGIN
    ASSERT (SELECT count(*) FROM public.contents) = 1, 'Owner lost access to the lesson';
    ASSERT NOT EXISTS (SELECT FROM storage.objects WHERE bucket_id = 'materials'),
        'The lesson owner must not be able to read original PDF metadata directly';
END $$;
RESET ROLE;
DO $$ BEGIN
    ASSERT (SELECT count(*) FROM storage.objects WHERE bucket_id = 'materials') = 1,
        'The migration changed the stored object';
    ASSERT (SELECT count(*) FROM study_usage.daily_usage WHERE owner = 'synthetic' AND requests = 1) = 1,
        'The migration changed the retained meter row';
END $$;
-- Exercise the bucket restriction even in the presence of a permissive policy.
INSERT INTO storage.buckets (id, name, public) VALUES ('read-control', 'read-control', false);
INSERT INTO storage.objects (bucket_id, name) VALUES ('read-control', 'control.pdf');
CREATE POLICY rehearsal_broad_read ON storage.objects FOR SELECT TO authenticated USING (true);
SET LOCAL ROLE authenticated;
DO $$ BEGIN
    ASSERT (SELECT array_agg(bucket_id) FROM storage.objects) = ARRAY['read-control'],
        'The restriction must deny materials even when another policy allows reads';
END $$;
ROLLBACK;
SQL
echo 'Direct material reads denied with the parent present; privileged fixture and meter rows preserved'

createdb rollback_check
pg_restore --exit-on-error --single-transaction -d rollback_check before-meter.dump
psql -XAtq -v ON_ERROR_STOP=1 -d rollback_check <<'SQL' | grep -qx t
SELECT to_regnamespace('study_usage') IS NULL
    AND (SELECT count(*) = 1 FROM public.contents WHERE title = 'Before meter')
    AND (SELECT relrowsecurity FROM pg_class WHERE oid = 'public.contents'::regclass)
    AND EXISTS (SELECT FROM storage.buckets WHERE id = 'materials' AND NOT public AND file_size_limit = 20971520)
    AND EXISTS (SELECT FROM pg_extension WHERE extname = 'vector' AND extversion = '0.8.2');
SQL
psql -XAtq -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM study_usage.daily_usage" | grep -qx 1
echo 'Pre-meter restore preserved the synthetic lesson, RLS, pgvector and private fixture; source ledger remained intact'
echo 'VERIFIED'
