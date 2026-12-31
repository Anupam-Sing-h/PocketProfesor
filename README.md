# PocketProfessor

PocketProfessor uses Next.js, FastAPI and Supabase Postgres with pgvector. The current app can ingest text PDFs and individual captioned YouTube videos, generate flashcards and quizzes, stream document chat and record study progress. Schedules, mind maps, knowledge graphs and collection imports are planned. The local [Phase 2 setup](docs/PHASE-2.md) uses a private library and server-side usage limits.

**Keep production paused.** Use synthetic material on loopback only. Do not connect this checkout to a hosted project, import legacy data or supply personal session cookies. The sample below requires no accounts, secrets or paid services.

## Start the seeded dashboard

Use Node 22.22.2, npm 11.7.0, uv 0.13.17 and PowerShell 7.3 or later. uv reads the Python 3.13.18 pin from `backend/.python-version`. Start in a clean checkout with no local environment files. If your working directory already has credentials or installed packages, export the committed source into a new directory first.

```powershell
$sample = Join-Path ([IO.Path]::GetTempPath()) ("pp-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $sample
git archive --format=tar --output="$sample/source.tar" HEAD backend frontend scripts
tar -xf "$sample/source.tar" -C $sample
Set-Location $sample
Get-Location
```

In the first terminal, run these commands from the clean root. Initial installs need access to the Python and npm registries.

```powershell
Set-Location backend
uv python install
uv sync --frozen
uv run --frozen --offline python seeded.py
```

In a second terminal at the same clean root, build and start Next.js.

```powershell
Set-Location frontend
$env:BACKEND_URL = "http://127.0.0.1:8000"
$env:NEXT_PUBLIC_API_URL = "/api"
$env:SEEDED_DEMO = "1"
$env:NEXT_PUBLIC_SUPABASE_URL = "http://127.0.0.1:8000"
$env:NEXT_PUBLIC_SUPABASE_ANON_KEY = "synthetic"
$env:NEXT_TELEMETRY_DISABLED = "1"
npm ci --no-audit
npm run build
npm start -- --hostname 127.0.0.1 --port 3000
```

Open the [Axes dashboard](http://127.0.0.1:3000/study/10000000-0000-4000-8000-000000000001) or find Axes in the [library](http://127.0.0.1:3000/library). Use the local fixture identity `axes@example.invalid` with the test word `sample`. Sign out and use `empty@example.invalid` with the same test word to see an empty library. For Axes expect one card, one question and one previous question in chat. Reload to check the same sample. Use Ctrl+C in each terminal to stop.

The sample runs the actual FastAPI read routes with an in-memory stand-in for the Supabase REST API. Study writes return 405. The sample issues short-lived synthetic sessions on loopback. Use only the reading views. The separate [isolated database rehearsal](supabase/rehearsal/run.py) exercises real Postgres and PostgREST. From a Git checkout with Docker Desktop running on the desktop-linux context, run `uv run --project backend --frozen python supabase/rehearsal/run.py`. Never apply the local legacy migration to a hosted project.

## Release checks

From a clean root with the servers stopped, run `pwsh -NoProfile -File scripts/check.ps1`. It installs locked dependencies, checks Python consistency, runs Ruff and pytest, scans both dependency trees, runs ESLint, TypeScript and Vitest, builds Next.js, probes the dashboard and its five API reads on ports 3000 and 8000, then checks both lockfiles for changes. The **Release checks** workflow runs on pull requests and pushes to main. Its Monday 04:23 UTC schedule runs the audit subset (`-AuditOnly`). Audits contact PyPI and npm. A failed scan blocks the check.

After installation, run the default tests offline without provider credentials.

```powershell
Push-Location backend
uv run --frozen --offline pytest -q
Pop-Location
Push-Location frontend
npm test
Pop-Location
```

Change Python dependencies in `backend/pyproject.toml` and regenerate `uv.lock` with `uv lock` in that directory. Test and lint groups install by default. Diagnostics and audit tools have separate groups. The check script audits temporary hashed exports of runtime dependencies and all groups. The rehearsal builds from the same runtime lock. Update frontend dependencies with npm and review both package files together. Keep the Next.js lint preset on the same patch. Review any audit finding, its affected path and the next review date before accepting a release.

## API and limits

[Interactive API docs](http://127.0.0.1:8000/docs) and [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) list FastAPI routes. The browser uses `NEXT_PUBLIC_API_URL` (normally `/api`). Next.js uses the server-only `BACKEND_URL` for forwarding. FastAPI uses `FRONTEND_URL` for CORS.

- `GET /health` checks liveness. `GET /ready` requires server configuration and a successful anonymous app_ready RPC. Expect 503 during database loss. Readiness makes no model call.
- A PDF can contain up to 200 pages and 20 MiB of file data. The multipart request has another 64 KiB for overhead. Use text PDFs. There is no OCR.
- A supplied transcript can contain up to 200,000 Unicode code points within a 2 MiB request. Chat accepts 4,000 code points. Other write requests allow 64 KiB. Both byte and character limits apply. Oversized input returns 413.
- Each API process admits four concurrent ingestion, generation or chat operations. At capacity it returns 503 with a one-second retry hint. Check whether a write succeeded before trying again. The [account and host budgets](docs/PHASE-2.md) also apply. Imports require a UUID in `Idempotency-Key`. Generation and chat require a UUID in `request_id`.

Outside the sample, use `SUPABASE_URL` and `SUPABASE_ANON_KEY` in FastAPI and the corresponding `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` in Next.js. Remove legacy privileged keys from the environment. The model setting `GEMINI_API_KEY` is server-only. No live calls are approved. The configured defaults are `LLM_MODEL=gemini-3.5-flash-lite` and `EMBEDDING_MODEL=models/gemini-embedding-001`. Staging must independently confirm availability, SDK compatibility and embedding dimensions with authorized synthetic requests. Only after separate staging and cost approval, run `uv run --frozen --no-default-groups python -m tools.smoke_models --live` in `backend` with an authorized staging key. This sends two synthetic requests. Hosted upload limits, deployment settings and provider permissions remain unverified. Local checks grant no rollout approval.

## Screenshots

[Screenshots from the earlier app](docs/Images) show the library, study dashboard, flashcards, quizzes, and chat.

## License

This project is for educational purposes.
