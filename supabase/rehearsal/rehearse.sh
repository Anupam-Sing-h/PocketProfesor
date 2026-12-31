set -euo pipefail
umask 077
[[ "$PWD" == /work && -f /.dockerenv && ! -e .env && ! -e /var/run/docker.sock ]]
[[ "$(ls /sys/class/net)" == lo ]]
export PGHOST=/work PGUSER=postgres
unset PGPORT PGDATABASE PGOPTIONS PGSERVICE
src=pp0_src_0840a609
dst=pp0_dst_0840a609
migration=supabase/migrations/20261216140828_local_legacy_baseline.sql
initdb -U postgres -D data --no-locale -E UTF8 -A trust >/dev/null
pg_ctl -D data -l server.log -o "-k /work -c listen_addresses='' -c ivfflat.probes=100" -w start >/dev/null
trap 'pg_ctl -D data -m fast -w stop >/dev/null' EXIT
psql -XAtq -v ON_ERROR_STOP=1 postgres <<'SQL' | grep -qx t
SELECT current_setting('listen_addresses') = '' AND inet_server_addr() IS NULL;
SQL
echo 'Isolation passed: loopback only, PostgreSQL socket only'
createdb -T template0 "$src"
createdb -T template0 "$dst"
psql -Xq -v ON_ERROR_STOP=1 postgres <<'SQL'
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE ROLE authenticator LOGIN NOINHERIT;
GRANT service_role TO authenticator;
SQL

psql -Xq "$src" -f "$migration" 2> guard.log
grep -Fq 'Requires isolated Phase 0 cluster' guard.log
psql -XAtq -v ON_ERROR_STOP=1 "$src" <<'SQL' | grep -qx t
SELECT NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace)
   AND NOT EXISTS (SELECT FROM pg_default_acl WHERE defaclnamespace='public'::regnamespace)
   AND NOT EXISTS (SELECT FROM pg_extension WHERE extname='vector')
   AND NOT EXISTS (SELECT FROM pg_proc WHERE pronamespace='public'::regnamespace)
   AND NOT EXISTS (SELECT FROM pg_namespace n, aclexplode(n.nspacl) a
                   WHERE n.nspname='public' AND a.grantee='anon'::regrole);
SQL
echo 'Migration guard rejected unmarked database'

psql -Xq -v ON_ERROR_STOP=1 postgres -c "ALTER DATABASE $src SET pp0.disposable = 'on'"
target="postgresql://postgres@127.0.0.1:5432/$src?host=%2Fwork&sslmode=disable"
supabase --version
supabase db reset --remote="$target" --no-seed --yes > reset.log 2>&1 || {
    grep -Eo '([A-Za-z]+Error|ECONNREFUSED|ENOENT|[A-Z0-9]{5}: [a-z ]+)' reset.log | head -5
    exit 1
}
psql -XAtq -v ON_ERROR_STOP=1 "$src" <<'SQL' | grep -qx t
SELECT EXISTS (SELECT FROM supabase_migrations.schema_migrations WHERE version='20261216140828')
    AND NOT EXISTS (SELECT FROM public.contents);
SQL
echo 'Supabase CLI reset passed: empty migrated source'
psql -Xq -v ON_ERROR_STOP=1 "$src" -f fixture.sql
echo 'Migrated source'
psql -Xq -v ON_ERROR_STOP=1 "$src" -f check.sql
pg_dump -Fc -f synthetic.dump "$src"
pg_restore -e -1 -d "$dst" synthetic.dump
for db in "$src" "$dst"; do
    pg_dump --schema-only "$db" | sed '/^\\restrict /d; /^\\unrestrict /d' > "$db.sql"
done
diff -q "$src.sql" "$dst.sql"
echo 'Restored target with matching schema dump'
psql -Xq -v ON_ERROR_STOP=1 "$dst" -f check.sql
psql -XAtq -v ON_ERROR_STOP=1 "$dst" -f supabase/catalog.sql > inventory
grep -F 'column|public.chunks.embedding public.vector(768)' inventory
grep -F 'routine|public.match_chunks(' inventory
psql -XAtq -v ON_ERROR_STOP=1 "$dst" -f fingerprint.sql > actual
diff -u expected.txt actual
echo 'Restored catalog matches hosted fingerprints'
psql -XAtq -v ON_ERROR_STOP=1 "$dst" -c "SELECT version(), extversion FROM pg_extension WHERE extname='vector'"

psql -Xq -v ON_ERROR_STOP=1 postgres -c "ALTER DATABASE $dst SET pp0.disposable = 'on'"
psql -Xq -v ON_ERROR_STOP=1 "$dst" <<'SQL'
INSERT INTO quizzes(content_id, question, options, correct_answer, explanation, order_index)
SELECT id, 'Second?', '["First","Second","Third","Fourth"]', 'B', 'Second.', 0
FROM contents WHERE title='Control';
SQL
for migration in 20261217*.sql; do
    psql -Xq -v ON_ERROR_STOP=1 "$dst" -f "$migration"
done
psql -XAtq -v ON_ERROR_STOP=1 "$dst" <<'SQL' | grep -qx Second
SELECT correct_answer FROM quizzes WHERE question='Second?';
SQL
export PGRST_DB_URI="postgresql://authenticator@/$dst?host=/work"
export PGRST_SERVER_HOST=127.0.0.1 PGRST_SERVER_PORT=3000
unset PGRST_DB_ANON_ROLE
PGRST_JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export PGRST_JWT_SECRET
postgrest --version
postgrest > postgrest.log 2>&1 &
rest_pid=$!
trap 'kill "$rest_pid" 2>/dev/null || true; pg_ctl -D data -m fast -w stop >/dev/null' EXIT
python -B - <<'PY'
from http.client import HTTPConnection
import time
for _ in range(100):
    conn = HTTPConnection("127.0.0.1", 3000, timeout=2)
    try:
        conn.request("GET", "/contents?select=id&limit=0")
        if conn.getresponse().status == 401:
            print("PostgREST refused the unsigned control request")
            break
    except OSError:
        pass
    finally:
        conn.close()
    time.sleep(.1)
else:
    raise SystemExit("PostgREST readiness failed")
PY
python -B api_check.py
for db in "$src" "$dst"; do
    expected=1
    psql -XAtq -v ON_ERROR_STOP=1 "$db" <<'SQL' | grep -qx "$expected"
SELECT flashcards_reviewed FROM study_progress WHERE content_id='10000000-0000-4000-8000-000000000001';
SQL
done
echo 'Independent SQL readback: source=1 restored=1 after one new review'
