# Phase 2 local account isolation

Use synthetic data only. Keep production paused, billing disabled and the legacy project disconnected. Start with a fresh Supabase project. Apply the account, usage, materials access and PDF recovery migrations in order in `supabase/migrations`. The guarded SQL under `supabase/legacy` belongs to a separate recovery exercise. Never map legacy rows to new accounts.

Hosted staging bucket setup requires separate approval after the migrations are verified. Run `backend/.venv/Scripts/python.exe -B supabase/staging/create_materials_bucket.py --apply` with the staging secret key supplied as `SUPABASE_STAGING_STORAGE_KEY` in the operator's process environment. The command targets only `pocketprofessor-staging`. It creates or verifies a private, PDF-only `materials` bucket with a 4 MiB limit through the Storage API. An existing bucket with different settings stops the command. Read back the settings before using the bucket. During rollback, keep the bucket private and use the Storage API to remove any approved synthetic objects before removing the empty bucket.

## Sessions and permissions

Use the same project URL and public anonymous key for the browser and FastAPI. Keep registration and anonymous accounts disabled. Use pre-created synthetic users for local checks. The browser exchanges email and password with Supabase Auth, keeps the access token in session storage for that tab and discards the refresh token. The supported Next path is `/api`. It forwards a bearer header, disables response caching and uses no session cookies. This avoids ambient cookie authentication. Script injection could still expose the token. Protect the origin and use HTTPS outside loopback.

FastAPI asks Auth for the current user before parsing the body of a matched account route. It refuses missing, invalid, expired and anonymous sessions. Auth outages fail closed. Each request uses a fresh PostgREST client with the same bearer through streaming and background work. PostgREST checks the token and the database enforces ownership. No worker key is needed. Only the readiness function is open to the anonymous API role. Keep the private function schema outside the exposed API schemas.

Expiry and 401 clear the private view. Sign-out clears the current tab immediately and requests local session termination at Auth. Other tabs have independent sessions. A copied access token can remain valid until expiry. Use short token lifetimes. The browser never silently refreshes.

All application tables require a user ID. Composite foreign keys bind children to the same owner and parent. Grading and activation check the caller before writing. The current ingestion paths save extracted material without persisting original PDFs. The private `materials` bucket denies direct user downloads, listing and signing, even for the lesson owner. Direct user writes remain disabled. The separate setup credential is used for staging fixture setup and cleanup.

Step 3D.2 found that managed Storage could serve a cached owner PDF after the lesson was deleted. Keep direct user access disabled until a download path can check live lesson ownership for each request and prevent shared or client caching. Applying the policy at the origin cannot revoke bytes a client already received or invalidate previously issued links and cached responses. Review those separately before a hosted rollout. [Supabase guidance on cached private assets](https://supabase.com/kb/troubleshooting/storage-private-bucket-files-still-accessible-after-remove-access-or-logout)

FastAPI handles the local video route so admission happens before caption retrieval. The Next transcript adapter remains in `frontend/src/lib/youtube-transcript.ts` for comparison on an approved host. No hosted path is qualified. Never inject a personal YouTube session.

## Shared PostgreSQL limits

Use the same PostgreSQL database for the meter and Supabase lesson data and the same limits across all API processes. The migration creates the private `study_usage` schema and a `study_meter` role without login rights. The role can read, insert and update counters and leases. It has no direct grants on lesson tables. Two meter-only PDF functions bind a job to its reservation and mediate writes under the current lease. Keep the schema out of PostgREST and give no web or user role membership. Account reads still use the caller's bearer token.

For local tests, the rehearsal provisions a separate `api_meter` login with `NOINHERIT` and grants it `study_meter`. FastAPI reads `USAGE_DATABASE_URL` from the backend environment or its private settings file. Use a dedicated login with only that membership, an explicit database and a local socket or loopback host. Never use a database owner or send this setting to Next.js. The runner sets it for you. The migration expects a fresh cluster with no existing role of that name. If the name collides, stop and inspect membership and ownership before proceeding.

Missing or inaccessible accounting returns 503 for metered work. Worker threads run each accounting transaction so a stalled connection leaves the event loop available for saved reads. The readiness probe checks meter privileges without taking the write lock. The read-only seeded demo skips the meter probe and refuses writes. There is no SQLite fallback. The old `USAGE_DB_PATH` has no effect. Use a fresh synthetic database. This migration does not convert previously used SQLite counters. Never cut over an active budget to an empty ledger.

| Budget | Account | All accounts sharing the database |
|---|---:|---:|
| Import jobs at once | 1 | 2 |
| Generation or chat jobs at once | 1 | 2 |
| Jobs per UTC day | 20 | 120 |
| Provider attempts per UTC day | 80 | 240 |
| Tokens per UTC day | 1,000,000 | 5,000,000 |
| Upload bytes per UTC day | 64 MiB | 256 MiB |

These are local engineering defaults. They authorize no spend. Override daily values with `USAGE_{USER,GLOBAL}_DAILY_{JOBS,REQUESTS,TOKENS,UPLOAD_BYTES}` and global concurrency with `USAGE_GLOBAL_{IMPORT,GENERATION}_CONCURRENCY`. The existing request size and process capacity limits still apply.

Each ledger write takes the same PostgreSQL advisory lock before checking either budget. It uses the database clock and reads committed values after acquiring the lock. The lock is released before any provider call. A timeout fails closed. A crash after dispatch can leave the full estimate charged. Uploads count PDF file bytes or the JSON import body. Each model call, embedding batch and retry reserves its request and estimated tokens before dispatch. The estimate uses UTF-8 bytes plus framing and the output cap. Reported usage replaces the estimate. Missing or uncertain reports retain it. A lease expires after 15 minutes without another attempt. Expired work cannot charge against a newer lease. Already dispatched charges remain. Daily counters switch at midnight UTC. Each attempt settles on its dispatch day.

Keep a UUID stable for the same request. An active duplicate, changed payload or repeated video import returns 409. A completed generation, chat or PDF replays stored data without another provider call. A failed attempt can retry with the same input and ID, subject to the remaining budget. Save and reuse the exact JSON body. An exhausted budget returns 429 before dispatch. Streams already open report errors in the stream. A background failure marks the import as failed. The browser displays warning headers at 50%, 75% and 90% when available before the response starts. Saved material remains readable.

To resume an interrupted PDF after a refresh, reselect the original file with the same filename in the same signed-in browser tab. Use the resume control on the lesson if its upload was acknowledged. After a lost response, select the file on the upload page to reuse the saved ID. The tab keeps the request ID and a file fingerprint. The API skips committed embedding batches. If a provider debit was committed but its result is uncertain, the API retains that debit and stops that batch rather than sending another provider request.

## Verification and hold points

Run `backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py` from the repository root with Docker Desktop. The runner builds from pinned dependencies and executes with networking disabled. The CLI resets a socket-only database. The test uses signed synthetic identities, a loopback Auth response, real PostgREST, pgvector and RLS, a Storage metadata fixture and a counted provider substitute. It checks cross-account reads and writes, grading, search, chat deletion, uploads, replay, concurrent rejection, retry and independent SQL results. Use `--legacy` only for the separate recovery exercise with the historical application at 5eb4c49.

The replacement check gives each process a fresh local path. It restarts PostgreSQL after the first quiz. With a daily cap of one request, the same quiz must replay with HTTP 200 and a new request must return 429. Both the provider log and the version table must contain one entry. A separate three-account race, denied login, simulated midnight and expired lease check exercise the real ledger.

Run `backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py --step5-offline` to interrupt PDF workers during admission, after a committed batch and before publication. The isolated database checks the recovered lesson, exact chunk indexes, usage records and stale-worker write denial.

### Backup and rollback

Stop all writers before taking a consistent database backup. Keep the meter role definition and grants with the recovery instructions. Database dumps do not provision cluster roles. Restore into a separate empty target and compare counters, leases, saved versions, role privileges and RLS before switching connections. Keep metered writes off if any record differs. Preserve the original database until the restored target passes.

The rehearsal restores a pre-meter snapshot into a separate database and checks the synthetic lesson and RLS. This rollback target is for read-only recovery. After metered operations have started, restore the matching ledger too or roll forward. Never reset usage by pointing workers at the pre-meter snapshot. The rehearsal also restores the application and ledger archives together and compares all ledger rows. It does not restore managed Auth configuration or Storage file bytes.

Run `backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py --migrations` for the focused migration and rollback rehearsal. It uses the cached, pinned `public.ecr.aws/supabase/postgres:17.12.0.006` image and checks PostgreSQL 17.12 and installed pgvector 0.8.2. It verifies that the migrations create no bucket, supplies the existing private bucket as a local fixture, forces a transaction failure to check role rollback, and restores the pre-meter snapshot while leaving the source ledger intact.

For the browser check follow the seeded instructions in the README. Open the first library, visit Axes, sign out and go Back. Expect the sign-in form. The second account must still show an empty library after reload.

Managed Auth, file transfers through the Storage service, durable hosted quotas, provider billing and staging isolation still require separate checks. Before Phase 3 staging, verify an isolated target and qualify those service boundaries with synthetic accounts. If isolation fails, stop writes and keep access restricted. Roll forward with a correction or restore a verified new-environment backup. Keep RLS enabled and legacy data disconnected.

## Staging decision

**NO-GO for hosted staging and Phase 3.** The local replacement test addresses loss of usage on an ephemeral API disk. It cannot prove managed permissions, connection limits or host recovery. See the [zero-cost staging plan](STAGING-PLAN.md).
