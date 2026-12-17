# Phase 2 local account isolation

Use synthetic data only. Keep production paused, billing disabled and the legacy project disconnected. Start with a fresh Supabase project. Only the account migration belongs in its migration path. The guarded SQL under `supabase/legacy` belongs to a separate recovery exercise. Never map legacy rows to new accounts.

## Sessions and permissions

Use the same project URL and public anonymous key for the browser and FastAPI. Keep registration and anonymous accounts disabled. Use pre-created synthetic users for local checks. The browser exchanges email and password with Supabase Auth, keeps the access token in session storage for that tab and discards the refresh token. The supported Next path is `/api`. It forwards a bearer header, disables response caching and uses no session cookies. This avoids ambient cookie authentication. Script injection could still expose the token. Protect the origin and use HTTPS outside loopback.

FastAPI asks Auth for the current user before parsing the body of a matched account route. It refuses missing, invalid, expired and anonymous sessions. Auth outages fail closed. Each request uses a fresh PostgREST client with the same bearer through streaming and background work. PostgREST checks the token and the database enforces ownership. No worker key is needed. Only the readiness function is open to the anonymous API role. Keep the private function schema outside the exposed API schemas.

Expiry and 401 clear the private view. Sign-out clears the current tab immediately and requests local session termination at Auth. Other tabs have independent sessions. A copied access token can remain valid until expiry. Use short token lifetimes. The browser never silently refreshes.

All application tables require a user ID. Composite foreign keys bind children to the same owner and parent. Grading and activation check the caller before writing. The private materials bucket permits reads only at an owned account/content/file path with a live parent. Direct uploads, changes and deletions are disabled. The current ingestion paths do not persist original files. Keep object writes disabled until a metered upload path is separately qualified.

FastAPI handles the local video route so admission happens before caption retrieval. The Next transcript adapter remains in `frontend/src/lib/youtube-transcript.ts` for comparison on an approved host. No hosted path is qualified. Never inject a personal YouTube session.

## Local limits

The API host owns one persistent SQLite file, defaulting to `backend/usage.sqlite3`. All processes must open the same durable file through `USAGE_DB_PATH`. Keep it outside served directories with access restricted to the API. Separate replicas or ephemeral files break the shared limit. Do not scale out or resume hosted traffic on this configuration.

| Budget | Account | All accounts on the host |
|---|---:|---:|
| Import jobs at once | 1 | 2 |
| Generation or chat jobs at once | 1 | 2 |
| Jobs per UTC day | 20 | 120 |
| Provider attempts per UTC day | 80 | 240 |
| Tokens per UTC day | 1,000,000 | 5,000,000 |
| Upload bytes per UTC day | 64 MiB | 256 MiB |

These are local engineering defaults. They authorize no spend. Override daily values with `USAGE_{USER,GLOBAL}_DAILY_{JOBS,REQUESTS,TOKENS,UPLOAD_BYTES}` and global concurrency with `USAGE_GLOBAL_{IMPORT,GENERATION}_CONCURRENCY`. The existing request size and process capacity limits still apply.

An immediate SQLite transaction checks both budgets and reserves the job. Uploads count PDF file bytes or the JSON import body. Each model call, embedding batch and retry reserves its request and estimated tokens before dispatch. The estimate uses UTF-8 bytes plus framing and the output cap. Reported usage replaces the estimate. Missing or uncertain reports retain it. A lease expires after 15 minutes without another attempt. Expired work cannot charge against a newer lease. Already dispatched charges remain. Daily counters switch at midnight UTC. Each attempt settles on its dispatch day.

Keep a UUID stable for the same request. An active duplicate, changed payload or repeated import returns 409. A completed generation or chat replays stored data without another provider call. A failed attempt can retry with the same input and ID, subject to the remaining budget. Save and reuse the exact JSON body. An exhausted budget returns 429 before dispatch. Streams already open report errors in the stream. A background failure marks the import as failed. The browser displays warning headers at 50%, 75% and 90% when available before the response starts. Saved material remains readable.

## Verification and hold points

Run `backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py` from the repository root with Docker Desktop. The runner builds from pinned dependencies and executes with networking disabled. The CLI resets a socket-only database. The test uses signed synthetic identities, a loopback Auth response, real PostgREST, pgvector and RLS, a Storage metadata fixture and a counted provider substitute. It checks cross-account reads and writes, grading, search, chat deletion, uploads, replay, concurrent rejection, retry and independent SQL results. Use `--legacy` only for the separate recovery exercise with the historical application at 5eb4c49.

For the browser check follow the seeded instructions in the README. Open the first library, visit Axes, sign out and go Back. Expect the sign-in form. The second account must still show an empty library after reload.

Managed Auth, file transfers through the Storage service, durable hosted quotas, provider billing and staging isolation still require separate checks. Before Phase 3 staging, verify an isolated target and qualify those service boundaries with synthetic accounts. If isolation fails, stop writes and keep access restricted. Roll forward with a correction or restore a verified new-environment backup. Keep RLS enabled and legacy data disconnected.
