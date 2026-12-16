"""Rehearse the historical UUID proposal only. No hosted connection or application settings."""

import json
from pathlib import Path
import subprocess
import sys

from pydantic import ValidationError

here = Path(__file__).resolve().parent
root = here.parents[1]
sys.path.insert(0, str(root / "backend"))
from app.models.schemas import ContentResponse, FlashcardResponse, QuizQuestionResponse

source = subprocess.check_output(
    ["git", "show", "840a6095327336bc982ad9f0a3cbed0f53c5b3b4:docs/phases/phase1-project-scaffolding.md"],
    cwd=root, text=True, encoding="utf-8",
)
ddl = source.split("### Step 14:", 1)[1].split("```sql\n", 1)[1].split("```", 1)[0]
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
psql -Xq -v ON_ERROR_STOP=1 "$src" <<'DDL'
@DDL@
@FIXTURE@
DDL
echo 'Historical source' >&2
psql -Xq -v ON_ERROR_STOP=1 "$src" -f check.sql
pg_dump -Fc -f synthetic.dump "$src"
pg_restore -e -1 -d "$dst" synthetic.dump
echo 'Restored target' >&2
psql -Xq -v ON_ERROR_STOP=1 "$dst" -f check.sql
psql -XAtq -v ON_ERROR_STOP=1 "$dst" > inventory <<'CATALOG'
@CATALOG@
CATALOG
grep -F 'column|public.chunks.embedding public.vector(768)' inventory >&2
grep -F 'routine|public.match_chunks(' inventory >&2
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
result = subprocess.run(
    ["docker", "--context", "desktop-linux", "run", "-i", "--rm", "--network", "none",
     "--user", "postgres", "--entrypoint", "bash",
     "public.ecr.aws/supabase/postgres:17.12.0.006", "-es"],
    input=script.encode(), stdout=subprocess.PIPE, check=True,
)
content, card, question, pg, vector = json.loads(result.stdout)
print("PostgreSQL", pg, "vector", vector)
if ContentResponse.model_validate(content).id != "10000000-0000-4000-8000-000000000001":
    raise ValueError("Unexpected restored lesson ID")
print("Restored content ID accepted")
for model, row in [(FlashcardResponse, card), (QuizQuestionResponse, question)]:
    try:
        model.model_validate(row)
    except ValidationError as exc:
        if [(e["loc"], e["type"]) for e in exc.errors()] != [(("id",), "int_parsing")]:
            raise
        print(model.__name__, "UUID rejected by integer ID field")
    else:
        raise RuntimeError("Reassess historical ID mismatch")
print("Historical restore passed. Item ID compatibility FAILED. Hosted schema unknown.")
