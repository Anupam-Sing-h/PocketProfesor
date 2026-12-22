# Private staging at ₹0

**Decision on 20 December 2026.** GO for local Phase 2 checks only. NO-GO for provisioning, deployment, production access and Phase 3. The proposed monthly service charge is ₹0 only if every check below passes. A free plan alone cannot guarantee that ceiling.

## Evidence and limits

The last read-only account check found Learning Platform inactive, PocketProfesor suspended and six Vercel production aliases returning 503 with DEPLOYMENT_PAUSED. Production pause does not establish preview isolation. The Supabase organization quoted zero monthly cost for a new project. One other free Render service was unsuspended. These are prior observations. No hosted setting was checked or changed during the quota implementation.

The [local rehearsal](PHASE-2.md) tests the FastAPI routes with a counted provider, PostgreSQL, PostgREST and synthetic identities. PostgreSQL now keeps usage outside the API filesystem. The current rehearsal uses an Auth stub and Storage metadata. The earlier local service tests do not establish managed behavior on this revision.

## Capacity and isolation checks before approval

| Component | Proposed use | Stop condition |
|---|---|---|
| [Supabase Free](https://supabase.com/docs/guides/platform/billing-on-supabase) | One fresh project with a private bucket, synthetic accounts and no legacy link. Recheck the quote, active-project allowance, database and object sizes, egress and connection capacity. | Any nonzero quote, shared production credential, missing role support or insufficient allowance. |
| [Render Free](https://render.com/docs/free) | One API instance. Use PostgreSQL for all usage. Reserve at most 10 running hours for the first synthetic trial and include idle time. | Fewer than 10 hours left after reserving other workloads, billable bandwidth or build overages, or no way to restrict access. |
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | Separate project and protected test URLs only. Check eligibility, build and transfer allowance and access protection on every alias. | Public access, a production fallback, an automatic deployment or a paid feature requirement. |
| AI and video | Counted local substitutes only. Budget zero external provider requests. | Any need for a real provider credential, external transcript request or paid inference. |

Render shares 750 free hours per workspace per month. A continuously running service in a 31-day month could consume 744 hours, leaving six. Do not assume a ten-hour trial fits. Shorten or defer it after checking actual capacity. Do not disrupt other services. Verify a hard stop on overages before any use. Count builds, data transfer, database storage and backup storage separately. If a free control is unavailable, keep the trial local.

## Proposed order after separate approval

1. Recheck pauses, preview access and outstanding session revocation. Inventory destination identifiers and reject any production match. Use separate project names, credentials, callback URLs and explicit origins. Disable automatic deployment and inherited secrets. Restrict the API independently of the web frontend. CORS alone cannot restrict direct clients.
2. Provision only the approved empty target. Keep signup disabled and RLS enabled. Use the public project key and user sessions for study data. Store the dedicated meter login only in FastAPI. Require verified TLS and confirm the connection mode supports transaction-scoped locks and roles. Expose neither the ledger nor private functions through PostgREST.
3. Before any hosted test, separately approve the build and verify a counted provider substitute with external calls blocked. The synthetic profile selects a local substitute. No hosted substitute is configured. Confirm synthetic sign-in, owner-only file bytes, rejected writes, logout, direct API denial and separation of preview credentials.
4. Repeat the one-request replacement test on the chosen host. Compare SQL and provider counts after a restart and service replacement. Rehearse recovery on an isolated target and stop writes on any mismatch. Measure connection demand and latency under concurrent requests.
5. Obtain separate permission for a bounded resumable batch trial and record actual usage and projected monthly cost before deciding on Phase 3. Leave production paused throughout. Any charge, isolation failure or uncertain usage requires stopping the trial and preserving the evidence.

## Local synthetic rehearsal

The `synthetic-staging` profile is for a clean local export. Only the loopback fixtures below are approved. A hosted URL, provider key, service key, missing proxy secret or invalid mode stops startup. Render and Vercel runtime markers also stop startup. Never change the mode to work around a failed check. Keep the regular local profile separate. It still supports the existing live adapters and a 20 MiB PDF limit.

Use the [FastAPI settings](staging-backend.example) and [Next.js settings](staging-frontend.example) as references. They contain no credentials. The blank secret deliberately fails validation. Each rehearsal generates a fresh 32-byte random value in memory. A paired run needs the same 64-character lowercase hexadecimal value on both servers. Keep it out of browser settings, URLs, logs, shell history and Git. Restart both processes with a fresh value after a suspected disclosure. Start with an empty environment and no inherited project settings.

| Boundary | Local contract |
|---|---|
| Browser | Next.js on 127.0.0.1 port 3001. Only the relative `/api` path and fixture Auth on port 55431. |
| Next.js | The server replaces caller-supplied proxy headers with its own `X-Study-Proxy` and forwards the user bearer only to the fixed API origin on port 8001. Session checks use the separate Auth endpoint. Redirects fail. |
| FastAPI | The proxy credential is mandatory even on health, readiness and documentation routes. Account routes additionally verify the bearer. A missing, wrong or repeated proxy header returns 403. |
| Database | Dedicated `pp_stage` database with the restricted `api_meter` login on loopback port 55432 or the rehearsal's private /work socket. The Auth and PostgREST gateway uses a synthetic public marker. |
| Uploads | Both limits default to 4 MiB. Set both templates to the same integer from 1 to 4 and rebuild the frontend. The request envelope allows 64 KiB for multipart metadata. |
| Provider | Fixed sample cards, eight quiz items, deterministic 768-dimensional embeddings, sample translation and streamed chat. These fixtures test application behavior only. They do not assess learning quality. |

Use a fresh build for each public configuration. Next.js records a digest of the public settings in the build ID and refuses startup if the mode, Auth settings, API base or upload limit changes. Set `NEXT_TELEMETRY_DISABLED=1` before building and starting. Do not inherit HTTP proxy variables or Node environment proxy flags. Staging checks these at startup and on proxy calls. The staging browser policy blocks remote images, frames and media and limits connections to the same origin and local Auth.

### Commands and expected observations

Use the [clean export procedure](../README.md#start-the-seeded-dashboard) with the locked dependencies installed. Run these commands from the repository root. Include the supabase directory in the export for the Docker rehearsals. The proxy probe builds Next.js, so use a disposable export for it. No credentials are required.

```powershell
backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py --staging
backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py
backend/.venv/Scripts/python.exe -B scripts/staging_proxy.py
```

The first command runs FastAPI against signed fixture identities, a loopback Auth adapter, real PostgREST and PostgreSQL inside a network-disabled container. Expect direct access 403, owner 200, other account 404, missing session 401 and readiness 200. Video import must return 403 with no retrieval, charge or insertion. An exact 4 MiB PDF should finish. An extra byte must fail before charging. Check the durable request count against the fixture counters after replay. A failed attempt retains its debit. Counters in memory reset with the process. PostgreSQL remains authoritative.

The second command exercises the ordinary account, restart and recovery checks. The third uses a built Next.js server with loopback receivers standing in for Auth and FastAPI. It checks forwarded headers, browser scripts, responses and the upload boundary. These are separate checks. They do not qualify a managed gateway, an external host or a live AI provider.

### Decision and stop conditions

**GO for local synthetic testing only. NO-GO for cloud provisioning, deployment and Phase 3.** The owner confirmed personal use, no linked Render payment method and Google session revocation during the prior preflight. Existing preview credentials overlap production scopes. Never reuse those projects or their variables. Recheck actual remaining allowances and independent access controls before approving any provisioning.

Hosted operation requires a separate reviewed change to pin only newly approved origins, public project identity and TLS-verified database endpoints. Decide how authenticated health checks will work before enabling any traffic. Verify every alias and direct URL, both accounts, managed file access, rollback and replacement under the cost ceiling. Stop on any destination mismatch, external provider attempt, missing counter, unprotected path or uncertain cost. Keep production paused.

## Hosted target preflight

Run the local preflight once dedicated staging resources have been approved. Supply two credential-free JSON documents. Use the approved target record for `--approved` and an independently collected provider readback for `--observed`. Both documents use the same fields. The checker verifies agreement and the checked-out revision. It makes no network calls and does not check the live resources.

```powershell
backend/.venv/Scripts/python.exe -B scripts/check_hosted_staging.py --approved path/to/approved.json --observed path/to/observed.json
```

| Section | Fields and expected values |
|---|---|
| Root | `revision` is the 40-character Git commit SHA. Include `render`, `vercel`, and `supabase`. |
| `render` | `workspace_id`, `service_id` and the dedicated service's origin in the form `https://<name>.onrender.com`. `plan` is `free` and `auto_deploy` is `false`. |
| `vercel` | `team_id`, `project_id` and the complete `origins` array in the form `https://<name>.vercel.app`. `plan` is `hobby` and `protection` is normalized to `all_deployments_vercel_authentication`. |
| `supabase` | `project_ref` and `api_origin` identify `pocketprofessor-staging`. `meter_host`, `meter_port`, `meter_database`, `meter_user` and `meter_sslmode` identify its session pooler, restricted login and `verify-full` TLS configuration. The document contains no passwords or connection URLs. |

Use provider-generated hostnames with no custom domains, paths, ports, or trailing slashes. The current synthetic profile remains loopback-only. Before approving a hosted build, recheck current allowances and overage behavior, confirm the provider records match the approved target, and verify that every Vercel URL requires authentication. Review any protection exceptions, shared links, inherited settings, and automation bypass grants. A successful local preflight does not grant deployment approval. [Render Free limits](https://render.com/docs/free) · [Vercel deployment protection](https://vercel.com/docs/deployment-protection)
