# Step 3 smoke test for pocketprofessor-staging

**Local runner only.** Production and legacy stay paused and disconnected. No hosted execution, hosted changes, deployment or Phase 3 work is authorized.

## Run the offline rehearsal

From the repository root on Windows with Docker Desktop running, use the following command.

```powershell
backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py --step3
```

The runner requires the cached rehearsal image pinned in [run.py](../supabase/rehearsal/run.py). If it is missing, stop. The command cannot build or pull it. It accepts no target, credentials or extra arguments. Docker starts a disposable container with networking disabled and no host mounts. All test accounts, file bytes, database rows and usage records live inside it.

Read the final exit code and output. Expect exit 0 and `PASS local Step 3` after the SQL and cleanup checks. A failed assertion or incomplete run gives no pass. The container has a 150-second timeout.

The rehearsal uses FastAPI, PostgREST, PostgreSQL and both account migrations. Local fixtures simulate password login, bearer expiry, logout, signed links and PDF delivery. The Storage fixture checks the migrated object policies before returning private bytes. Three local FastAPI processes share the same meter. This run cannot verify browser behavior, managed Supabase services or hosted cost. The remaining sections describe a separately authorized managed test.

## Conditions for a future run

- Obtain separate approval for the exact staging project reference, read-only preflight, fixture writes, test and cleanup. Match the Auth, Storage, PostgREST and database destinations to that reference. Stop on a missing or shared destination. Never fall back to another project.
- Require evidence of ₹0 incremental cost, sufficient free capacity for the run and cleanup, and no billable overages. Limit the run to 15 minutes, two synthetic password accounts, two small lessons, two distinct PDFs under 32 KiB each and two successful simulated generations. Use no email delivery, external AI, video, hosted builds or deployment. Stop if the cost ceiling is uncertain.
- Confirm both [Phase 2 migrations](PHASE-2.md), disabled signup and anonymous accounts, and a private PDF-only `materials` bucket with a 4 MiB limit. Missing prerequisites need a separate decision. Do not repair them during the test.
- The [synthetic profile](STAGING-PLAN.md) accepts loopback fixtures only. A managed run needs a separately reviewed local runner with pinned staging destinations, verified TLS, a counted local provider and all other outbound traffic blocked. Keep the proxy check and session validation. Never relax the existing guards. Without that runner, report the managed test as blocked.

## Test sequence

1. **Auth.** Use separate sessions for A and B. Confirm each password login returns its expected, distinct user ID. Check that a wrong password fails. Through the trusted proxy, expect 401 for missing, invalid and expired sessions on an account route. Direct FastAPI access without the proxy credential must return 403.
2. **Fixtures.** Give each user one ready lesson. In a separate approved setup step, use the Storage API to seed one unique PDF at `materials/<owner UUID>/<content UUID>/<file>.pdf`. Record each digest. Ingestion does not save the original. Keep setup privileges out of every user test. Use only the public project key and the respective user session.
3. **Row isolation.** Run both directions. Each user can read their lesson and sees only their own rows in lists. Request the other lesson by known ID through FastAPI and expect 404. Through PostgREST, try to read, update and delete the other row and insert with a forged owner. Expect no foreign data or changes. Read back as the owner after each attempt.
4. **Private bytes.** Each owner must download the matching PDF. The other user and an unauthenticated client must get no bytes or usable signed link. Check the public URL too. Neither user may list the other's file. Try direct upload, overwrite and deletion as each user, including on their own path. Verify unchanged digests and no new objects. A successful response with zero affected rows needs readback.
5. **Meter.** Use the sequence below. Then remove one synthetic parent under the approved cleanup scope and confirm its previously readable object is inaccessible through the owner session while the other file remains readable.
6. **Logout.** Sign A out. Confirm the client clears private data and the next request without a bearer returns 401. B must still read B's lesson. Verify A's old bearer fails after expiry. Sign B out. Logout alone does not prove immediate access-token expiry.

## Meter evidence

Use a fresh UTC day with zero usage for the test identities and shared counter, no competing traffic and no midnight rollover. Require a session expiry that fits the run window without changing hosted settings. Set limits in the proposed local runner only. Allow one provider request per account and two globally. Each successful quiz uses one counted call with fixed token usage. Keep other limits above fixture demand.

| Action on `/generate-quiz` | Expected result | Cumulative calls | SQL requests A / B / shared |
|---|---|---:|---|
| A requests B's lesson | 404, no version | 0 | 0 / 0 / 0 |
| A requests A's lesson | 200, one saved version | 1 | 1 / 0 / 1 |
| Restart only the local runner and replay A's identical request ID and body | 200, same version ID | 1 | 1 / 0 / 1 |
| A uses a fresh request ID | 429, daily limit | 1 | 1 / 0 / 1 |
| B requests B's lesson | 200, one version for B | 2 | 1 / 1 / 2 |
| Restart the local runner with only the per-account cap raised to two. B uses a fresh request ID | 429, daily limit | 2 | 1 / 1 / 2 |

Read `study_usage.daily_usage` after each step through the restricted meter connection. Compare token totals with the counted calls across all processes. Confirm two saved versions overall, no active leases in `study_usage.work`, no user access to the meter and no meter access to lesson rows. The last request isolates the shared limit because B has one personal request left.

## Stop and close

Stop on any leak, unexpected write, destination mismatch, external provider attempt, cost uncertainty or counter mismatch. Preserve redacted evidence and perform only approved cleanup. Remove the two objects through the Storage API, then remaining fixture rows and test accounts. Verify absence by fixture ID. Leave the bucket, policies, migrations and ledger intact. Never reset shared counters.

Record UTC time, revision, staging reference, A/B labels, expected and actual results, digest matches, counter deltas, external call count, cost evidence and cleanup status. Exclude credentials, tokens, signed URLs and file contents. Mark PASS only after every check and cleanup succeeds with ₹0 incremental cost. Record FAIL for a violated expectation and INCONCLUSIVE for missing evidence. No result authorizes deployment or changes to production or legacy.
