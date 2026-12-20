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
3. Before any hosted test, separately approve the build and verify a counted provider substitute with external calls blocked. The rehearsal injects its substitute locally. No hosted substitute is configured. Confirm synthetic sign-in, owner-only file bytes, rejected writes, logout, direct API denial and separation of preview credentials.
4. Repeat the one-request replacement test on the chosen host. Compare SQL and provider counts after a restart and service replacement. Rehearse recovery on an isolated target and stop writes on any mismatch. Measure connection demand and latency under concurrent requests.
5. Obtain separate permission for a bounded resumable batch trial and record actual usage and projected monthly cost before deciding on Phase 3. Leave production paused throughout. Any charge, isolation failure or uncertain usage requires stopping the trial and preserving the evidence.
