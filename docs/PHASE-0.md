# PocketProfessor recovery baseline

Updated 17 December 2026 | Private local branch | **GO for local Phase 1A engineering only**

## Phase 0 closeout

All ten decisions are approved. Phase 1A can address dependency and release checks locally after a separate instruction. No later phase has started. Keep production paused, previews restricted and tests synthetic. No approval to publish, spend, import data or deploy follows from this assessment. Never include the isolated legacy migration in a hosted migration chain.

### Acceptance evidence

- [x] Known production services paused or suspended. The provider checks below cover Supabase, Render and both Vercel production deployments. Preview access is owner-reported. Gemini controls and the restart decision remain open.
- [x] Empty rebuild and sample identifiers. The Supabase CLI applied the migration to a disposable database. FastAPI read restored IDs 41 and 42 through PostgREST. SQL independently confirmed that a progress update changed only the restored target.
- [x] Synthetic recovery. The local archive restored nine rows, the expected links, sequence state and search results. Eight groups of restored catalog metadata matched the hosted project.

### Git evidence

Ran `git branch -avv`, `git log --all`, `git ls-remote --symref origin` with HEAD, heads and tags, `gh repo view` and `gh pr view 1`. The old Learning-Platform origin resolves to public Anupam-Sing-h/PocketProfesor. Remote HEAD and local main were 704107d. Remote fix/legacy-security-hotfix and local equivalent were b31c1dc. Draft #1 was open to main at that head. Tag v0-legacy resolved to 20e7118 locally and remotely. Main differs from the tag only in README. Step 3 repeated the remote reference and PR checks. Only main and the hotfix were published. Draft #1 remained open. The application diff against 840a609 was empty. The local L3 bundle for 1631e5f is in `.proof/20261217T084448Z-phase0-step1-final`.

Local phase-1-security-hotfix ends at 5c0061d. Its child docs/refresh-audit-roadmap at 840a609 is the base of chore/phase-0-baseline, created with `git switch --no-track -c chore/phase-0-baseline 840a609`. These three branches were absent from remote heads. At creation `git rev-list --left-right --count main...HEAD` gave 1 and 8. The public hotfix has a different history. `git diff --stat b31c1dc 840a609` showed only README, audit and roadmap. No merge needed. Keep this history private even if a later tip removes those files. The root ignore protects the untracked historical transcript from ordinary staging on this branch.

### Environment and immediate exposure

GitHub deployment and status reads via `gh api repos/Anupam-Sing-h/PocketProfesor/deployments` and each event's statuses endpoint returned these successful Vercel events. Branch tracking and preview settings come from the owner. Verify current traffic separately.

| Environment | Evidence | Unknown and verification |
|---|---|---|
| Vercel frontend | Production 4037027398 at 704107d on March 11, preview 8597947052 at b31c1dc on December 16 | Check active Production source, aliases, protection, Node runtime and API target in project settings. |
| Vercel backend | Production 4037023947 at 704107d on March 11, preview 8597955346 at b31c1dc on December 16 | Check current source, runtime and any access rules covering the default production alias. Standard Protection excludes it. |
| Render | Suspended. Dashboard showed Python 3 Free, Anupam-Sing-h/PocketProfesor on main and last successful commit 91292d5. Events recorded a failed deployment of 704107d. Owner reports PR previews off. | Before resuming, check exact Python version, start command, inbound restrictions and whether the frontend uses this backend. |
| Supabase database and Storage | The Learning Platform project runs PostgreSQL 17.6. No registered migrations or Storage buckets. Owner saw no backup in the dashboard. | Verify each deployment uses this project. Confirm Data API exposure, backup schedule, retention and last successful recovery point in provider settings. |
| Gemini | The owner's LearnAI screenshots showed Free tier, one key and 53 requests over 90 days. The owner reports a working standard key and wants to stay free. | Verify key restrictions, deployment mapping and [active model limits](https://ai.google.dev/gemini-api/docs/rate-limits) before resuming. |

The 90-day view showed 97,299 input tokens and 72,257 output tokens, with 429 and 503 errors near October 1. It did not show a numeric monthly spend or establish current model availability. Leave billing disabled. No Gemini call or account change was made. Check [Google's key guidance](https://ai.google.dev/gemini-api/docs/api-key) before reusing an older key. Use synthetic material for testing. [Google's unpaid service terms](https://ai.google.dev/gemini-api/terms) prohibit submitting sensitive, confidential or personal information.

[Supabase database backups](https://supabase.com/docs/guides/platform/backups) cover Storage metadata only. If the application uses buckets, confirm an independent copy of object bytes and a recovery test for those files. A listed database backup alone cannot close the recovery gate.

The owner reports no custom domain. [Vercel assigns addresses](https://vercel.com/docs/domains/working-with-domains) and [Standard Protection excludes production domains](https://vercel.com/docs/deployment-protection). [Render web services](https://render.com/docs/web-services) have a separate default address. The Supabase connector provided catalog access. Render and Vercel status checks are recorded below. No live application probes were made. Public reachability and any past misuse remain unknown.

At 704107d, backend/app/main.py registers routers without identity checks. backend/app/database.py uses a shared service key. backend/app/routers/content.py:229-249 lists full rows and deletes by ID. Legacy diagnostic handlers remain on main. Frontend protection alone leaves direct API routes independent. Keep both API deployments offline until access controls are verified. Check each alias before opening traffic. Review access and cost logs privately. Identify and revoke any associated personal Google session with owner approval. Keep transcript paste in scope. Confirm preview credentials and databases are isolated. Keep all legacy rows and related objects isolated under Decision 9. No assignment or migration is planned.

### YouTube session check on 17 December 2026

Before removal, the Vercel backend dashboard listed YOUTUBE_COOKIES for All Environments. Its connector lookup returned 404. The frontend connector returned two entries and neither was this key. Render's name-only API returned seven direct names without the key. The suspended service dashboard showed no linked environment groups or secret files. The variable was absent from backend/.env, frontend/.env.local and the checked Windows process, user and machine environments.

The [frontend fallback](../frontend/src/app/api/process-video/route.ts#L48) still invokes /process-video. The [backend](../backend/app/services/youtube_service.py#L38) reads YOUTUBE_COOKIES from the process environment and can attach parsed cookies to transcript requests. The reference also exists at 91292d5, 704107d and b31c1dc. Presence of the setting does not establish validity or actual use. No value was revealed or tested. No Google session was changed.

With owner approval, I removed only YOUTUBE_COOKIES from pocket-profesor-backend. Vercel listed Production, Preview, Development and all custom environments in the confirmation. The dashboard reported success. A reload showed the other six names and no cookie entry. The Shared tab showed no linked variables. General settings still showed 503 DEPLOYMENT_PAUSED. No redeployment or resume occurred. The local observation record is in `.proof/vercel-cookie-removal.json`.

[Vercel changes](https://vercel.com/docs/environment-variables) apply to new deployments. The owner reported completing Google session cleanup. Source revocation was not independently verified. Keep existing deployments restricted and [check the associated session](https://support.google.com/accounts/answer/3067630) before restart.

## Local inventory

Next.js App Router has 13 route files under frontend/src/app/api. The browser uses NEXT_PUBLIC_API_URL and server routes use BACKEND_URL. FastAPI registers content, cards, quiz, chat and progress. Ingestion extracts text, chunks and embeds in process. The shared Supabase client stores rows and calls match_chunks. No application bucket requirement was established. Check Storage separately. No tracked Vercel or Render manifest was found.

Backend configuration names in backend/app/config.py are SUPABASE_URL, SUPABASE_SERVICE_KEY, GEMINI_API_KEY, FRONTEND_URL, LLM_MODEL, EMBEDDING_MODEL and YOUTUBE_COOKIES. Code defaults are gemini-3.5-flash-lite and models/gemini-embedding-001. Hosted values and key classes remain unknown. Do not reuse hosted credentials locally.

| Command or source | Result on existing installation |
|---|---|
| node -v, npm.cmd -v, npm.cmd ls --depth=0 --offline | Node 22.22.2, npm 11.7.0, Next 15.5.26, React 19.1.0, Tailwind 4.2.1. Extraneous modules present. Main pins Next 15.5.12. |
| backend virtualenv, importlib.metadata, pip check | Python 3.13.1. All 16 requirements matched. No broken requirements. FastAPI 0.133.0, Pydantic 2.12.5, supabase 2.28.0, google-genai 1.3.0. No full Python lock. |
| Selected pytest command in [audit](AUDIT.md#verification-record) | 28 passed, two warnings. Fake store ignores equality filters. Avoid unrestricted discovery due to live scripts. |
| Local tsc --noEmit --incremental false and eslint src | Both exited 0. Unused NextRequest and getName warnings. |
| docker version, npm exec with supabase@3.6.0 | Docker Desktop Linux engine 29.8.1. CLI 3.6.0 via npm cache. |

The [audit](AUDIT.md#a2-the-dependency-release-check-has-expired) records a failed production npm audit and an outstanding Python audit. No new vulnerability scan, production build or application dependency change was made.

### Clean Windows setup

Use PowerShell 7, Git, tar.exe, Python 3.13.1 and Node 22 with npm 11.7.0. From the repository root, create a fresh scratch directory. Stop on any command failure. Use only the four tests below because other scripts may call live services.

```powershell
$python = "$HOME\AppData\Local\Programs\Python\Python313\python.exe"
& $python -V  # Expect 3.13.1. Adjust the path for other installations.
$work = New-Item -ItemType Directory -Force -Path ".proof/install-$(New-Guid)"
git archive --format=tar --output="$work/clean.tar" 8a3e37d -- frontend ':(exclude,glob)frontend/**/.env*' ':(exclude,glob)frontend/.env*' backend/app ':(exclude,glob)backend/app/**/.env*' backend/requirements.txt backend/tests/conftest.py backend/tests/test_routes.py backend/tests/test_ai_retry.py backend/tests/test_content.py backend/tests/test_chat_stream.py
tar.exe -xf "$work/clean.tar" -C "$work"
Push-Location "$work/backend"
& $python -B -m venv venv
.\venv\Scripts\python.exe -B -m pip --isolated install -r requirements.txt
.\venv\Scripts\python.exe -B -m pip check
.\venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/test_routes.py tests/test_ai_retry.py tests/test_content.py tests/test_chat_stream.py
Pop-Location
Push-Location "$work/frontend"
npm.cmd ci --no-audit --no-fund
.\node_modules\.bin\tsc.cmd --noEmit --incremental false
.\node_modules\.bin\eslint.cmd src
Pop-Location
```

The Windows run used a Python 3.13.1 interpreter directly and isolated registry settings. See `.proof/clean-step1/report.txt` for exact commands. The archive contained no environment files. All 16 Python pins matched, pip check passed and 28 tests passed with two deprecation warnings. npm ran on Node 22.15.0 and added 775 packages. TypeScript passed. ESLint reported the two unused names above. Application files match 8a3e37d. Transitive dependencies can drift on Windows. The Linux constraints apply only to the rehearsal.

## Hosted inspection and containment

### Supabase paused on 16 December 2026

The owner authorized an interruption. The Supabase plugin matched the previously inspected Learning Platform project on the Free plan and listed no branches. The pause request succeeded. The project was ACTIVE_HEALTHY before the pause. Both get_project and list_projects then showed PAUSING and finally INACTIVE at 17:09:35 UTC. The local readback is in `.proof/supabase-pause-20261216.json`. No production SQL changes, restores or deployments were made. The application recovery proof at 53db978 remains separate from this service status check.

On 17 December the plugin still reported INACTIVE. The pause leaves grants intact. Keep the project paused. The plugin cannot list backups and the dashboard recheck was unavailable. No hosted recovery point, retention window or restore has been verified. Before restart, confirm a dated recovery point and a protected restore destination with the owner. Review by 1 March 2027. The [pausing guide](https://supabase.com/docs/guides/platform/free-project-pausing) says one year. The [earlier policy](https://supabase.com/changelog/27497-paused-free-plan-projects-are-restorable-for-90-days) and plugin documentation say 90 days. The review date is a precaution.

### Render and Vercel containment on 16 December 2026

The owner authorized Render suspension, then both Vercel production pauses. Service controls were unavailable through the connectors at the time of the changes. Verification used the signed-in dashboards.

1. Render showed the PocketProfesor Web Service as Live. The initial confirmation attempt left it live. After the successful submission, a reload showed Suspended by you and Resume Web Service. Events recorded Service suspended at 22:54 local time. No deployment was triggered.
2. Only after the Render event appeared, the Vercel backend pocket-profesor-backend was paused. The reloaded General settings showed the paused banner, 503 DEPLOYMENT_PAUSED and Resume Project.
3. The frontend pocket-profesor was paused next. Its General settings showed the same status after a separate reload. The Supabase plugin then confirmed Learning Platform remained INACTIVE.

Local observations are in `.proof/render-suspension.json` and `.proof/vercel-production-pauses.json`. The 503 message came from Vercel's dashboard. No external HTTP probes were made. [Pausing Vercel production](https://vercel.com/docs/projects/managing-projects#pausing-a-project) leaves previews intact. The owner reports authenticated previews. Verify their access rules and separation from production credentials before using them. Gemini settings were untouched.

Step 3 plugin checks returned INACTIVE for Learning Platform and suspended for PocketProfesor in My Workspace. Both Vercel lookups succeeded but omitted pause status. The dashboard confirmations above remain the latest pause evidence. Recheck access and preview isolation before hosted work.

Do not resume services automatically. Confirm recovery access, provider budgets, session retirement and application protections first. Obtain owner approval for the exact services and revision. Render and Vercel have different last deployment records. Check each target before routing traffic.

### Findings before the pause

The Supabase plugin found one matching project named Learning Platform, the repository's former name. Its six public tables and search function match the application. On December 16 the plugin reported ACTIVE_HEALTHY and image 17.6.1.063. SQL ran with BEGIN READ ONLY, a statement timeout and ROLLBACK. The read-only setting returned on. Queries inspected catalogs, role privileges, session counts and aggregate Storage bucket configuration. No learner rows, keys or raw logs were retrieved. The migration list was empty.

**Treat the Data API as exposed until verified.** All six public tables have RLS disabled and full table grants to anon, authenticated and service_role. Both identity sequences grant all three roles access. The function grants EXECUTE to PUBLIC and these roles. The public schema permits usage. Default grants also apply to future objects created by postgres. No public or Storage policies were present. Storage objects and buckets have RLS enabled. The bucket count was zero.

The plugin confirmed one PostgREST session and that authenticator can assume anon. Effective anonymous SELECT and DELETE privileges were present on all six tables. No pgrst.db_schemas database or authenticator override was visible. The project tool omits the Data API toggle and schema list. The aggregate edge log check found no /rest/v1/ matches in the prior 24 hours. Neither inactivity nor an open database session establishes external access. Check [Data API settings](https://supabase.com/docs/guides/api/securing-your-api) for the enabled switch and exposed schemas. With owner approval, restrict direct access as well as the two API hosts. Disabling the Data API could interrupt both backends. Never apply the captured privileges to a networked instance.

Supabase advisors independently reported disabled RLS, a mutable function search path, vector in public, missing foreign key indexes and an unused index. No fixes were applied. Hosted extensions include public.vector 0.8.0, extensions.pgcrypto 1.3, extensions.uuid-ossp 1.1, extensions.pg_stat_statements 1.11, vault.supabase_vault 0.3.1 and pg_catalog.plpgsql 1.0. The migration creates vector. Built-in UUID generation and PL/pgSQL are available in PostgreSQL 17. Provider-managed schemas, unrelated extensions, role definitions and hosted data are excluded. There were no custom public triggers, enum types or domains.

## Rehearsal and recovery

From a clean checkout use Git, Docker Desktop with the desktop-linux context (Linux amd64) and Python 3.13. The host runner uses only the standard library. If the repository has no backend virtual environment, use `& $python -B supabase/rehearsal/run.py` with the interpreter above. Run from the repository root without linking a project or supplying credentials.

```powershell
backend/venv/Scripts/python.exe -B supabase/rehearsal/run.py
```

The [image build](../supabase/rehearsal/Dockerfile) needs registry access on a cold cache. It receives only the Dockerfile, requirements and Linux constraints. It pins Python 3.13.1, Supabase Postgres 17.6.1.063 and PostgREST 13.0.7 by digest and checks the CLI 3.6.0 archive against SHA-512. The runner sends the selected scripts, SQL, configuration and tracked application Python files to the disposable container after build. Docker inspection showed network mode none, no published ports and zero mounts.

The [rehearsal](../supabase/rehearsal/rehearse.sh) creates a socket-only cluster, role stand-ins and two empty template0 databases. It checks that [the migration](../supabase/migrations/20261216140828_local_legacy_baseline.sql) rolls back on an unmarked database even if psql continues. Only the source receives the disposable marker. Inside this container the CLI reset uses its `--remote` option for an explicit local Unix socket under /work. It checks migration history and an empty contents table before seeding. Never run that reset separately, bypass the guard or link a hosted project.

The source receives [synthetic fixtures](../supabase/rehearsal/fixture.sql). After [SQL assertions](../supabase/rehearsal/check.sql), pg_dump -Fc creates a local archive and pg_restore -e -1 restores it into the second database. Schema dumps must match after removing only random restrict markers. The runner repeats the assertions, inspects [catalog metadata](../supabase/catalog.sql) and compares [fingerprints](../supabase/rehearsal/fingerprint.sql) with the [hosted digests](../supabase/rehearsal/expected.txt). They cover eight relations' ACLs and RLS flags, 51 columns, 16 constraints, three default ACLs, eight indexes, the RPC, two sequences and vector. These checks compare selected attributes, not every platform setting. The RPC comparison ignores whitespace. Review definitions before updating expected results.

Both databases used PostgreSQL 17.6 and vector 0.8.0. Counts were contents 2, chunks 3, flashcards 1, quizzes 1, chat_history 1 and study_progress 1. The Axes lesson retained its links and 37.5 score. Both runs rejected duplicate progress, orphan rows and invalid status. Rolling back a deletion tested all five cascades and preserved the control lesson. Filtered search returned X then Y with similarities 1 and 0 and excluded a second lesson's identical vector. Probing all 100 IVFFlat lists checks fixture behavior only.

The [API check](../supabase/rehearsal/api_check.py) uses FastAPI TestClient, the application's Supabase client and a loopback adapter for /rest/v1. PostgREST refused an unsigned request. A temporary signed service role token allowed reads, scoped 404 checks, quiz key validation and a filtered match_chunks call. The progress endpoint incremented flashcards_reviewed. Separate SQL queries returned 1 on the source and 2 on the restored database. See local L3 evidence `.proof/20261217T084138Z-isolated-recovery` for 33957d5. This test excludes persisted grading, user authorization and managed Auth, Storage, Realtime and gateway behavior.

On failure inspect the first failed check and rerun from scratch. Docker removes the container and archive on exit. The dependency image can remain cached. Check for leftovers with `docker --context desktop-linux ps -a --filter label=pp0.rehearsal=local`. Do not expose the legacy grants. An earlier standard CLI stack published 57432 on all interfaces and was stopped before seeding. The complete managed stack remains untested.

## Contract comparison

Compare [historical SQL](phases/phase1-project-scaffolding.md#L621), [Pydantic](../backend/app/models/schemas.py) and [TypeScript](../frontend/src/types/index.ts).

| Hosted metadata | Application consequence |
|---|---|
| contents UUID and nullable source_url | Restored UUID string passed. TypeScript requires a URL string while Python permits null. |
| flashcards and quizzes use bigint generated by default as identity | The historical UUID proposal failed the models at d15a035. Hosted integer types fit Python. JavaScript numbers are safe only through 9007199254740991. No live IDs were sampled. Use exact string IDs across both clients if that range could be exceeded. |
| Five cascading content references, progress unique by content | Progress uses fractional scores. The client requires last_studied, absent from the router model. |
| chat_history UUID and JSONB sources | Python message model expects strings. The client accepts objects too. |
| chunks vector(768), cosine IVFFlat, match_chunks(vector,integer,uuid) | Hosted search also returns content_id, missing from the historical function. It permits a null filter and runs as invoker. The embedding service truncates to 768 dimensions. |

The API returns content_id on the card set while TypeScript also requires it per card. Quiz evaluation still returns a position instead of the stored ID. See audit A5. No application behavior changed.

## Independent review

Review found that a standalone guard could allow later grants when a SQL client continued after errors. The migration now runs in a transaction. The negative test checks the unmarked database with default psql error handling. Both identity checks now require is_called. The earlier UUID evidence covers only the historical experiment. Local proof stays under the ignored .proof directory. The secret scanner used built-in patterns because gitleaks was unavailable. A second review recommended an internal timeout in case the host runner disconnects. The container now enforces 150 seconds with a 10-second kill grace period. A shortened timeout test exited 124. Docker showed no remaining test containers.

## Product decisions

### 1. Audience approved on 17 December 2026

The long-term goal is for anyone to study through a browser without installing software. Start with the owner's private account. Expand through an invitation pilot and then consider public registration after privacy, reliability and cost checks. Each expansion requires separate approval. This choice grants no ownership of legacy rows and leaves production paused.

### 2. Initial release scope approved on 17 December 2026

The owner chose Option B with three additions for the first private release. The learner can organize a personal library, read structured notes, ask a source-grounded AI tutor questions, check citations, practise flashcards, take quizzes with explanations and review mistakes. Track actual study activity and performance, let the learner resume a session and preserve existing material if regeneration fails.

Include AI-generated study schedules, mind maps and knowledge graphs in that release. These are product requirements. Implementation and verification remain pending.

### 3. Supported learning materials approved on 17 December 2026

The owner chose Option B with YouTube playlists and GitHub repositories. Deliver the first release incrementally.

1. Start with text-based PDFs, pasted notes and transcripts, and public YouTube videos with permitted transcript access. Offer manual paste when automatic retrieval fails. Avoid personal session cookies.
2. Add DOCX, PPTX, TXT, Markdown and pasted or uploaded source code.
3. Add public web articles and limited collection imports. For public playlists, let the learner select individual videos and show skipped items. For public GitHub repositories, let the learner select documentation and text source files at a fixed revision. Never run repository code. Exclude credentials, binary files and generated dependencies.

The collection limits are a proposed first implementation. Preserve source locations where available. Preview the selection before processing and set item and size limits in Decision 8. Approval of an input format grants no permission to transmit its contents to an AI provider.

### 4. Cloud AI direction revised on 17 December 2026

Keep the provider interface, both tutor modes and all nine quality standards. Use server-side cloud generation and embeddings with one approved provider initially. Omit local model integration from the first release. Use ordinary application code for parsing, grading and progress where possible. No provider, model, spend or transfer of material has been authorized. Verify eligibility, retention, quotas and cost before enabling each provider. Review [Gemini API terms](https://ai.google.dev/gemini-api/terms) against intended use and audience before any rollout.

Source-only tutoring is the default. Cite imported material and acknowledge gaps. Extended explanation mode may add clearly labeled model knowledge and examples. Switching tutor modes does not authorize sending material elsewhere.

The owner approved nine quality standards.

1. Ground factual claims in supporting passages.
2. Acknowledge insufficient evidence instead of guessing.
3. Check coverage across the source and disclose omissions.
4. Validate structured outputs before saving them.
5. Preserve previous results until replacements pass validation.
6. Distinguish missing evidence, failed retrieval and incomplete generation.
7. Compare models on the same tasks and scoring criteria.
8. Explain hosted storage before upload. Require separate permission for AI processing and send only necessary excerpts.
9. Reuse results and bound inference costs.

Local inventory from Get-CimInstance, nvidia-smi and Get-PSDrive showed an eight-core Ryzen 7 5800H, about 15 GiB of usable RAM, a GTX 1650 with 4 GiB of video memory and about 62 GiB free on C. Model performance remains untested.

### 5. Modular architecture approved

Keep Next.js, one FastAPI backend and Supabase Postgres with pgvector. Keep long job state in the database. Prefer resumable batches using shared backend code. Defer a dedicated worker unless testing shows a need. Require interruption and replay checks before enabling large imports. No learner device runs a worker.

### 6. Private accounts approved

Use Supabase Auth with owner-only access, closed registration and MFA before remote access. Verify identity in FastAPI and enforce ownership through user-scoped database access and private storage policies. Keep secrets on the server. Test with two users and an anonymous session before using private material.

### 7. Hosted browser access selected

The owner authorized a cloud design. The proposed topology uses a hosted Next.js frontend, one hosted FastAPI service and managed Supabase for Auth, Postgres and private Storage. Keep Docker for development and recovery. No hosting purchase, deployment or restart is authorized. [Render Free](https://render.com/docs/free) sleeps after 15 idle minutes and is unsuitable for production. Confirm hosting terms and capacity before a pilot.

### 8. Controlled spending approved

Use eligible free infrastructure first. Development has a ₹0 budget. Planning ceilings of ₹500 per month for personal use and ₹1,500 for a small pilot require separate spending approval. Reassess public pricing from measured use. No paid calls or upgrades are authorized.

Start with one import and one generation at a time per account. Initial targets are PDF 20 MB and 200 pages, DOCX 10 MB, PPTX 15 MB, pasted text 100,000 characters, video two hours, five selected videos or 20 repository files per batch. Verify transport, extracted size and token limits first. Reject oversized input explicitly.

Reuse unchanged results. Reserve costs before dispatch, count embeddings and retries, and enforce account and global budgets. Warn at 50%, 75% and 90%. Stop new paid operations at 100% and preserve access to saved material.

### 9. Fresh start approved

Start with a separate secure environment and empty library. No legacy accounts, files, records, embeddings, credentials or history transfer. Leave the old project paused and untouched. Do not reset, delete, export, restore or assign old records. The provider may eventually make it unrecoverable. Review status by 1 March 2027. The new release has no dependency on recovering it.

The local archive proves synthetic recovery only. Define retention, acceptable loss and downtime for new data before private use. Test independent encrypted backup and isolated restoration of records and files, including ownership and search. [Database backups exclude Storage object bytes](https://supabase.com/docs/guides/platform/backups). The 9B schedule was not selected.

### 10. Progressive release approved

Keep development synthetic. Require separate approval at each transition to private cloud use, an invitation pilot of up to five trusted adults, controlled public beta and wider availability. Verify provider eligibility and audience restrictions first.

Before real use require independent review, no unresolved critical or high-risk release blockers, all isolation tests passing, exact deterministic grading on fixtures, safe regeneration, tested restore, no silent truncation or false completion, enforced concurrent budgets and keyboard and mobile support. Define the benchmark, scoring and critical failure rules before testing. Target at least 95% each for factual correctness and citation accuracy. These are future targets.

Measure pilot feedback, reliability, learning outcomes and costs. Before public beta verify abuse prevention, account verification, terms, privacy disclosures, export and deletion, monitoring and sustainable funding. Require operational evidence before wider release.
