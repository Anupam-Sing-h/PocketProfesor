"""Run the catalog-based migration and synthetic restore without network access."""

import json
from pathlib import Path
import subprocess
import sys

from api_check import check_api

here = Path(__file__).resolve().parent
root = here.parents[1]
sys.path.insert(0, str(root / "backend"))
ddl = (here.parent / "migrations" / "20261216140828_local_legacy_baseline.sql").read_text()
script = r"""
set -euo pipefail
cd "$(mktemp -d)"
export PGHOST="$PWD" PGUSER=postgres
initdb -U postgres -D data --no-locale -E UTF8 -A trust >/dev/null
pg_ctl -D data -l server.log -o "-k $PGHOST -c listen_addresses='' " -w start >/dev/null
src=pp0_src_0840a609
dst=pp0_dst_0840a609
createdb -T template0 "$src"
createdb -T template0 "$dst"
cat > check.sql <<'CHECK'
@CHECK@
CHECK
psql -Xq -v ON_ERROR_STOP=1 postgres <<'ROLES'
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
ROLES
cat > migration.sql <<'DDL'
@DDL@
DDL
psql -Xq "$src" -f migration.sql 2> guard.log
grep -F 'Requires isolated Phase 0 cluster' guard.log >/dev/null
psql -XAtq -v ON_ERROR_STOP=1 "$src" <<'EMPTY' | grep -qx t
SELECT NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace)
   AND NOT EXISTS (SELECT FROM pg_default_acl WHERE defaclnamespace='public'::regnamespace)
   AND NOT EXISTS (SELECT FROM pg_extension WHERE extname='vector')
   AND NOT EXISTS (SELECT FROM pg_proc WHERE pronamespace='public'::regnamespace)
   AND NOT EXISTS (SELECT FROM pg_namespace n, aclexplode(n.nspacl) a
                   WHERE n.nspname='public' AND a.grantee='anon'::regrole);
EMPTY
echo 'Migration guard rejected unmarked database' >&2
PGOPTIONS='-c pp0.disposable=on' psql -Xq -v ON_ERROR_STOP=1 "$src" -f migration.sql
psql -Xq -v ON_ERROR_STOP=1 "$src" <<'FIXTURE'
@FIXTURE@
FIXTURE
echo 'Migrated source' >&2
psql -Xq -v ON_ERROR_STOP=1 "$src" -f check.sql
pg_dump -Fc -f synthetic.dump "$src"
pg_restore -e -1 -d "$dst" synthetic.dump
for db in "$src" "$dst"; do
    pg_dump --schema-only "$db" | sed '/^\\restrict /d; /^\\unrestrict /d' > "$db.sql"
done
diff -q "$src.sql" "$dst.sql" >&2
echo 'Restored target with matching schema dump' >&2
psql -Xq -v ON_ERROR_STOP=1 "$dst" -f check.sql
psql -XAtq -v ON_ERROR_STOP=1 "$dst" > inventory <<'CATALOG'
@CATALOG@
CATALOG
grep -F 'column|public.chunks.embedding public.vector(768)' inventory >&2
grep -F 'routine|public.match_chunks(' inventory >&2
psql -XAtq -v ON_ERROR_STOP=1 "$dst" > actual <<'SIGNATURE'
@SIGNATURE@
SIGNATURE
diff -u - actual >&2 <<'EXPECTED'
@EXPECTED@
EXPECTED
echo 'Restored catalog matches hosted fingerprints' >&2
psql -XAt -v ON_ERROR_STOP=1 "$dst" <<'READ'
SELECT json_build_array(row_to_json(c),row_to_json(f),row_to_json(q),current_setting('server_version'),
    (SELECT extversion FROM pg_extension WHERE extname='vector'))
FROM contents c JOIN flashcards f ON f.content_id=c.id JOIN quizzes q ON q.content_id=c.id;
READ
pg_ctl -D data -m fast -w stop >/dev/null
"""
script = script.replace("@DDL@", ddl).replace("@FIXTURE@", (here / "fixture.sql").read_text())
script = script.replace("@CHECK@", (here / "check.sql").read_text())
script = script.replace("@CATALOG@", (here.parent / "catalog.sql").read_text())
script = script.replace("@SIGNATURE@", (here / "fingerprint.sql").read_text())
script = script.replace("@EXPECTED@", (here / "expected.txt").read_text().strip())
result = subprocess.run(
    ["docker", "--context", "desktop-linux", "run", "-i", "--rm", "--network", "none",
     "--user", "postgres", "--entrypoint", "bash",
     "public.ecr.aws/supabase/postgres:17.6.1.063", "-es"],
    input=script.encode(), stdout=subprocess.PIPE, check=True,
)
content, card, question, pg, vector = json.loads(result.stdout)
print("PostgreSQL", pg, "vector", vector)
if content["id"] != "10000000-0000-4000-8000-000000000001":
    raise ValueError("Unexpected restored lesson ID")
check_api(content, card, question)
print("Local baseline restored. No hosted data used.")
