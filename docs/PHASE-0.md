# PocketProfessor recovery baseline

16 December 2026 | Local only | **NO-GO for Phase 1A**

## Release gates

- [ ] Environment and containment. GitHub has deployment records, but operator-only access remains unproved. The owner confirmed Standard Protection on the Vercel backend. Restrict or suspend exposed services with explicit approval.
- [ ] Empty local rebuild and identifiers. No authorized hosted catalog was available. No migration has been accepted. The historical SQL restores but its item IDs fail both response models.
- [ ] Recovery. The synthetic historical rehearsal passed the SQL checks below. Repeat against reviewed migrations with managed schemas, grants and policies in place before checking this box.

### Git evidence

Ran `git branch -avv`, `git log --all`, `git ls-remote --symref origin` with HEAD, heads and tags, `gh repo view` and `gh pr view 1`. The old Learning-Platform origin resolves to public Anupam-Sing-h/PocketProfesor. Remote HEAD and local main were 704107d. Remote fix/legacy-security-hotfix and local equivalent were b31c1dc. Draft #1 was open to main at that head. Tag v0-legacy resolved to 20e7118 locally and remotely. Main differs from the tag only in README.

Local phase-1-security-hotfix ends at 5c0061d. Its child docs/refresh-audit-roadmap at 840a609 is the base of chore/phase-0-baseline, created with `git switch --no-track -c chore/phase-0-baseline 840a609`. These three branches were absent from remote heads. At creation `git rev-list --left-right --count main...HEAD` gave 1 and 8. The public hotfix has a different history. `git diff --stat b31c1dc 840a609` showed only README, audit and roadmap. No merge needed. Keep this history private even if a later tip removes those files. The root ignore protects the untracked historical transcript from ordinary staging on this branch.

### Environment and immediate exposure

GitHub deployment and status reads via `gh api repos/Anupam-Sing-h/PocketProfesor/deployments` and each event's statuses endpoint returned these successful Vercel events. Branch tracking and preview settings come from the owner. Verify current traffic separately.

| Environment | Evidence | Unknown and verification |
|---|---|---|
| Vercel frontend | Production 4037027398 at 704107d on March 11, preview 8597947052 at b31c1dc on December 16 | Check active Production source, aliases, protection, Node runtime and API target in project settings. |
| Vercel backend | Production 4037023947 at 704107d on March 11, preview 8597955346 at b31c1dc on December 16 | Check current source, runtime and any access rules covering the default production alias. Standard Protection excludes it. |
| Render | Owner confirms an active Web Service with an onrender.com address, tracking main with PR previews off | Check Events commit, runtime, start command, inbound restrictions and whether the frontend routes to this backend. Treat the direct address as a separate exposure. |
| Supabase database and Storage | Owner saw no backup in the dashboard. No confirmed recovery point. No repository migrations at base. CLI project listing exited 1. | Confirm backup visibility and permissions, project for each backend, Postgres version, migration history, API exposure, grants, bucket visibility, backup schedule, retention, latest successful restore point and separate object backups. |
| Gemini | Only code defaults known | In the matching AI Studio project verify model entitlement, usage, [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) and billing controls. Record the spending ceiling or its absence. No model calls made. |

[Supabase database backups](https://supabase.com/docs/guides/platform/backups) cover Storage metadata only. If the application uses buckets, confirm an independent copy of object bytes and a recovery test for those files. A listed database backup alone cannot close the recovery gate.

The owner reports no custom domain. [Vercel assigns addresses](https://vercel.com/docs/domains/working-with-domains) and [Standard Protection excludes production domains](https://vercel.com/docs/deployment-protection). [Render web services](https://render.com/docs/web-services) have a separate default address. No authenticated dashboard session was available to inspect. No live application probes were made. Public reachability and any past misuse remain unknown.

At 704107d, backend/app/main.py registers routers without identity checks. backend/app/database.py uses a shared service key. backend/app/routers/content.py:229-249 lists full rows and deletes by ID. Legacy diagnostic handlers remain on main. Frontend protection alone leaves direct API routes independent. Treat both API deployments as potentially exposed. With approval, limit all production entry points to operators or suspend them. Verify denial on every alias before resuming. Review access and cost logs privately. Check whether YOUTUBE_COOKIES is configured, retire any personal session and revoke it at its source with approval. Keep transcript paste in scope. Confirm preview credentials and databases are isolated. Keep unknown-owner rows and their related objects inaccessible pending verified ownership. Reconcile counts before assigning anything. Never infer ownership from time or a shared account.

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

The [audit](AUDIT.md#a2-the-dependency-release-check-has-expired) records a failed production npm audit and an outstanding Python audit. No fresh vulnerability scan, production build, clean install or dependency changes in this phase. For a fresh checkout use the observed runtimes, npm ci in frontend and a new virtual environment with backend/requirements.txt. Transitive Python versions may drift. The following rehearsal needs only Docker Desktop with the desktop-linux context, Git history including 840a609, Python and Pydantic 2.12.5.

## Rehearsal and recovery

Run at repository root in PowerShell with Docker Desktop running. No .env file is needed.

```powershell
backend/venv/Scripts/python.exe -B supabase/rehearsal/run.py
```

The runner reads only the pinned Step 14 SQL from docs/phases/phase1-project-scaffolding.md. It creates a new cluster in an auto-removed Supabase Postgres 17.12.0.006 container with networking disabled, no host mounts and socket-only PostgreSQL. It creates two template0 databases, applies historical DDL and fixture.sql only to the source, runs check.sql, makes a custom pg_dump and uses pg_restore in one transaction on the empty target. It repeats check.sql, checks catalog.sql and validates restored JSON with the application models. On error stop and inspect the failed assertion. Rerun from scratch. The archive never leaves the container. No hosted backup or rollback was attempted.

Observed PostgreSQL 17.12 and vector 0.8.2. Source and target counts in order were contents 2, chunks 3, flashcards 1, quizzes 1, chat_history 1 and study_progress 1. The Axes lesson retained its linked card, question, message and 37.5 score. Filtered match_chunks returned X then Y with similarities 1 and 0, excluding another lesson's identical vector. IVFFlat warned of low sample size. The check probes all 100 lists. This proves fixture behavior only. Exit 0 means the historical experiment reproduced the known type failure.

### Contract comparison

All hosted columns, indexes, grants and policies remain unknown. Compare [historical SQL](phases/phase1-project-scaffolding.md#L621), [Pydantic](../backend/app/models/schemas.py), [TypeScript](../frontend/src/types/index.ts) and actual handlers.

| Historical proposal | Observed application expectation |
|---|---|
| contents UUID, nullable source_url | Restored UUID string accepted. TypeScript requires a URL string, Python permits null. |
| flashcards and quizzes UUIDs | Both restored IDs failed int_parsing. Client uses number and answers use integer keys. Card content_id is on the API set, also required per card by the client. Quiz evaluation returns position. |
| Five cascading content references, progress unique by content | Progress reads by content and accepts fractional scores. Client requires last_studied, absent from router model. |
| chat_history UUID, JSONB sources | Python message model expects strings. Client accepts objects too. |
| chunks vector(768), cosine IVFFlat, match_chunks(vector,integer,uuid) | Embedding service truncates to 768. vector_store.py supplies query_embedding, match_count and filter_content_id. The historical function permits a null filter. |

If the hosted item IDs are UUIDs, preserve them as opaque strings throughout requests, responses, answer keys and results. If numeric, check JavaScript safe range and exact stored ID equality before accepting numeric contracts. Never use list positions or lossy conversion. These are pending decisions. No adapter or API round trip has been verified.

## Completing the baseline

1. Obtain an authorized read-only connection outside Git or have the owner run [catalog.sql](../supabase/catalog.sql) on the confirmed project. It reads catalog metadata only. Keep results private. It excludes expressions, role names and function bodies and cannot reconstruct the database alone.
2. Review a schema-only export privately outside the checkout. Inventory all application schemas, types, sequences, defaults, constraints, cascades, indexes, triggers, extensions and function bodies including search paths and privileges. Reconcile ACLs, default grants, RLS flags, policy predicates, Storage rules and bucket visibility with the catalog. Exclude provider internals, environment roles, secrets and data. Require independent review before accepting versioned SQL under supabase/migrations/.
3. The local CLI attempt with `supabase db start --workdir .` reached a healthy container but published port 57432 on all interfaces. It was stopped before loading fixtures. Setup exited 1. A loopback bridge test also published broadly. No Phase 0 database remained running. Do not retry on an exposed host. Use an isolated Docker host with verified inbound restrictions. Match the hosted major version first. The checked-in config is provisional and disables automatic seeding.
4. Only on a fresh, unlinked disposable stack with reviewed migrations, verify the target and run `supabase db reset --local --no-seed`. Compare the resulting catalog to the reviewed source. The historical scripts require a private socket and specific disposable database names. They deliberately reject a normal CLI database. Keep those guards. Build a separate fixture for the confirmed ID types and isolated CLI targets. Back up and restore into a second isolated compatible target. Repeat counts, joins, vector checks, permissions and API reads against restored records. Compare stored IDs through submission and retrieval. Preserve sanitized results. Discard only the disposable targets. Revert local proposals if they fail. No production reset, migration or restore.

## Independent review

Review found no hosted write path in the historical rehearsal. It flagged the missing evidence bundle and the difference between the socket-only harness and a future CLI reset. The procedure above now distinguishes them. Local proof at d15a035 passed the L3 check in `.proof/20261216T122833Z-historical-restore` with separate source, restore and model results. Only built-in secret patterns ran because gitleaks was unavailable. All three release gates remain open.

## Decision requested

Start with a private, single-operator study tool using synthetic PDFs and pasted transcripts. Test whether learners can trace a question to its source. Defer public uploads and invitations. A hosted pilot needs separate staging, ownership enforcement, cost ceilings and the later pilot gates. Confirm the intended audience, permitted sources, acceptable recovery point and downtime, and who can verify legacy ownership. Keep both deployments restricted until these checks are complete.
