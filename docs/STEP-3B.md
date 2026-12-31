# Step 3B local controller

[The original plan](STEP-3-SMOKE-PLAN.md) describes the two-account checks. This implementation authorizes no hosted activity. Production and legacy stay paused. The controller runs on the operator's machine and never starts a public server.

## Local verification

Run from the repository root with the locked backend environment. These commands use no hosted credentials.

```powershell
backend/.venv/Scripts/python.exe -I -B supabase/staging/managed_smoke.py
backend/.venv/Scripts/python.exe -B -m pytest -c backend/pyproject.toml -q --disable-socket -p no:cacheprovider supabase/staging
backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py --step3b-offline
```

The first command prints `DISARMED`. The second uses local fixtures and mocked HTTP transports. The last command requires the cached Windows Docker Desktop rehearsal image. It disables image pulls and networking and exercises the controller against local Auth and Storage substitutes, PostgreSQL, PostgREST and three fresh FastAPI quiz workers. Expect two saved versions before cleanup, two counted calls, 34 tokens, no remaining fixture rows or files and an offline pass. The earlier `--step3` command remains available.

## Expiry within 15 minutes

The observed Auth lifetime is 3,600 seconds. The runner authenticates each bearer through Auth, checks its issuer, subject, audience and lifetime, then verifies logout, refresh rejection and isolation of the other session. It moves only the test client's clock to the expiry boundary. The client withholds the expired bearer and FastAPI must return 401. Neither the OS clock nor hosted settings change.

This proves local token disposal. It cannot prove that the hosted verifier rejects a naturally expired token. The managed controller returns exit 2 after all other checks and cleanup succeed. Keep natural expiry marked INCONCLUSIVE unless a later authorization explicitly changes the acceptance criterion or permits a longer observation. Never keep a bearer on disk, forge a token, or shorten the project's JWT lifetime for this test.

## Requirements before any future managed run

Obtain explicit permission for fixture writes, execution, cleanup and retained meter entries. Recheck the exact project `pocketprofessor-staging` with reference `siyqanefdrhjfzrptqrp`. Confirm exclusive use, zero current-day shared usage for this smoke test, empty accounts and files, all five migrations, restricted roles and no outgoing hooks or email delivery. Review available Auth, database, connection, object and egress capacity including cleanup. Stop unless incremental cost is ₹0 and billable overages are excluded. A Free label alone is insufficient.

The controller requires an operator-supplied JSON record in `PP_STAGING_PREFLIGHT` based on separate read-only checks. Record the UTC epoch second as `checked_at`, the project `ref`, `plan` of `free`, exact session `pooler`, `jwt_seconds` of 3600 and the five ordered migration versions in `migrations`. The PDF recovery migration `20261227143000` must be present before the backend can pass readiness. Drain old PDF workers before applying it because it retires their write path. Verify the restrictive materials policy and the absence of the old owner policy before setting `direct_material_reads_disabled`. Separately reconcile previously exposed objects, links and CDN entries before approving a hosted rollout. Each boolean in [check_receipt](../supabase/staging/managed_guard.py) needs current affirmative evidence. Missing, uncertain, future or older-than-five-minute evidence blocks startup. Do not cross UTC midnight.

Use an isolated Python invocation from a clean working directory without a local .env file. The controller requires the exact argument sequence in `managed_guard.APPROVAL`. Only after authorization, supply `SUPABASE_STAGING_PUBLISHABLE_KEY`, `SUPABASE_STAGING_STORAGE_KEY` and `SUPABASE_STAGING_METER_DSN` in the process environment. Never put values in command arguments, logs or Git. The setup key must have staging Auth administration and Storage access. The controller removes it from the environment before creating workers. Browser, provider, database owner and management credentials have no role in this process.

The destination is fixed to the staging HTTPS origin and the verified session pooler on port 5432 with the project-specific api_meter login. HTTPS uses certificate verification without redirects or inherited proxies. PostgreSQL requires `verify-full` and the exact Step 2 public CA at `.proof/staging-step2-supabase-ca.crt`. The CA is untracked. A missing file or different digest stops execution. The application keeps its original startup guards. Only the local test process connects its data adapters to staging. Python sockets are restricted to loopback and the resolved HTTPS endpoint. Native libpq uses the separately validated connection string.

## Limits and recovery

The controller admits up to 220 HTTP requests and each of the three workers admits up to 36. The last three minutes and 48 additional controller requests are reserved for cleanup. The 15-minute cutoff controls admission. An in-flight request may finish later. The meter permits two simulated generations globally. It keeps the two work records and daily usage after teardown. Never reset counters or retry automatically.

Keep the redacted console output in a private local location. It records generated synthetic email addresses, owner and lesson IDs, exact object paths, negative insert IDs and digests. Cleanup targets the two generated lesson PDFs and possible extra.pdf probes, owner rows and exact Auth ID and email pairs. A failure triggers cleanup even during partial setup. If interrupted, use those identifiers for a separately authorized readback before any retry. Check again after timed-out writes settle. Never empty an entire bucket or delete an unrelated account.

Exit 1 means a gate or check failed. Exit 3 means cleanup or a network outcome needs reconciliation. After either exit, recheck any logged fixture IDs once outstanding writes settle, even if immediate cleanup succeeded. Exit 2 means only natural hosted expiry remains unproven after the bounded checks. The no-argument exit 0 is a safety check only. No result permits deployment or a production change.
