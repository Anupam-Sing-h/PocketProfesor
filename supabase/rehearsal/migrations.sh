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

createdb -T postgres pdf_recovery_upgrade
psql -Xq -d pdf_recovery_upgrade -v ON_ERROR_STOP=1 <<'SQL'
\i supabase/migrations/20261226145500_pdf_ingestion_checkpoints.sql
INSERT INTO public.contents(owner_id, id, title, source_type, raw_text, status)
VALUES ('10000000-0000-4000-8000-000000000001', '20000000-0000-4000-8000-000000000001',
        'Existing PDF', 'pdf', 'offline', 'ready');
INSERT INTO public.ingestion_jobs(owner_id, content_id, request_id, pdf_fingerprint)
VALUES ('10000000-0000-4000-8000-000000000001', '20000000-0000-4000-8000-000000000001',
        '30000000-0000-4000-8000-000000000001', repeat('a', 64));
INSERT INTO public.chunks(owner_id, content_id, chunk_index, chunk_text, embedding)
VALUES ('10000000-0000-4000-8000-000000000001', '20000000-0000-4000-8000-000000000001',
        0, 'offline', array_fill(1::real, ARRAY[768]));
INSERT INTO study_usage.work(owner, path, request_id, kind, fingerprint, expires_at, lease, completed)
VALUES ('10000000-0000-4000-8000-000000000001', '/process-pdf', '30000000-0000-4000-8000-000000000001',
        'import', repeat('a', 64), 0, repeat('b', 32), true);
INSERT INTO study_usage.daily_usage VALUES
    (current_date, '10000000-0000-4000-8000-000000000001', 1, 1, 8, 123),
    (current_date, '', 1, 1, 8, 123);
INSERT INTO study_usage.pdf_batch_attempts VALUES
    ('10000000-0000-4000-8000-000000000001', '/process-pdf', '30000000-0000-4000-8000-000000000001', 0);
CREATE TEMP VIEW pdf_upgrade_inventory AS SELECT jsonb_build_object(
    'contents', (SELECT jsonb_agg(to_jsonb(c) ORDER BY id) FROM public.contents AS c),
    'chunks', (SELECT jsonb_agg(to_jsonb(c) ORDER BY id) FROM public.chunks AS c),
    'jobs', (SELECT jsonb_agg(to_jsonb(j) ORDER BY id) FROM public.ingestion_jobs AS j),
    'work', (SELECT jsonb_agg(to_jsonb(w) ORDER BY owner, path, request_id) FROM study_usage.work AS w),
    'daily', (SELECT jsonb_agg(to_jsonb(d) ORDER BY day, owner) FROM study_usage.daily_usage AS d),
    'attempts', (SELECT jsonb_agg(to_jsonb(a) ORDER BY owner, path, request_id, first_chunk)
                 FROM study_usage.pdf_batch_attempts AS a)
) AS snapshot;
CREATE TEMP TABLE pdf_upgrade_before AS SELECT * FROM pdf_upgrade_inventory;
\i supabase/migrations/20261227143000_pdf_recovery_leases.sql
DO $$ BEGIN
    ASSERT (SELECT snapshot FROM pdf_upgrade_inventory) = (SELECT snapshot FROM pdf_upgrade_before),
        'PDF recovery migration changed existing PDF or usage rows';
    ASSERT NOT has_table_privilege('study_meter', 'public.contents', 'SELECT'),
        'Meter can read lesson rows directly';
    ASSERT NOT has_function_privilege('authenticated',
        'study_usage.write_pdf_checkpoint(text,text,text,text,jsonb)', 'EXECUTE'),
        'Authenticated callers can execute the worker routine';
END $$;
BEGIN;
SET LOCAL ROLE authenticated;
SET LOCAL request.jwt.claims = '{"sub":"10000000-0000-4000-8000-000000000001"}';
DO $$
DECLARE
    lesson constant uuid := '20000000-0000-4000-8000-000000000001';
BEGIN
    ASSERT EXISTS (SELECT FROM public.contents WHERE id = lesson AND status = 'ready');
    ASSERT EXISTS (SELECT FROM public.chunks WHERE content_id = lesson);
    UPDATE public.contents SET status = 'error' WHERE id = lesson;
    ASSERT NOT FOUND, 'Owner can bypass the worker for tracked PDF metadata';
    DELETE FROM public.chunks WHERE content_id = lesson;
    ASSERT NOT FOUND, 'Owner can bypass the worker to delete a tracked chunk';
    BEGIN
        INSERT INTO public.chunks(content_id, chunk_index, chunk_text) VALUES (lesson, 1, 'offline');
        RAISE EXCEPTION 'Owner can bypass the worker to insert a tracked chunk';
    EXCEPTION WHEN insufficient_privilege THEN
        NULL;
    END;
    DELETE FROM public.contents WHERE id = lesson;
    ASSERT FOUND, 'Owner cannot delete their tracked lesson';
    ASSERT NOT EXISTS (SELECT FROM public.chunks WHERE content_id = lesson);
    ASSERT NOT EXISTS (SELECT FROM public.ingestion_jobs WHERE content_id = lesson);
END $$;
RESET ROLE;
DO $$ BEGIN
    ASSERT (SELECT snapshot->'work' FROM pdf_upgrade_inventory) = (SELECT snapshot->'work' FROM pdf_upgrade_before)
        AND (SELECT snapshot->'daily' FROM pdf_upgrade_inventory) = (SELECT snapshot->'daily' FROM pdf_upgrade_before)
        AND (SELECT snapshot->'attempts' FROM pdf_upgrade_inventory) = (SELECT snapshot->'attempts' FROM pdf_upgrade_before),
        'Deleting the lesson changed meter history';
END $$;
ROLLBACK;
SQL
echo 'PDF upgrade preserved existing lessons, chunks and exact meter rows; owner read and deletion passed and direct checkpoint writes were denied'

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
