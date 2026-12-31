# Step 26. Hosted provider stop

The rehearsal used the protected `pocketprofessor-staging` Render API and the existing Step 25 synthetic water-treatment lesson. It used image digest `sha256:183672ef44a24b39d5d3a0907449f5551595305101cfc2c1c6086d9d2782a530` from commit `716a2d67baa6a9a872165000c9fd779d45488ba1`.

The first pause deploy, `dep-dcprh9d9fdbs73cnho7g`, reached the graph request. The trial's response helper rejected the expected HTTP 503 before it could check the error code. It restored the normal worker as `dep-dcprhpflk1mc73at7udg`. The corrected trial checked the response status and error code directly. The original ledger matched the snapshot before the retry.

The stop is a startup setting. The rehearsal set `PROVIDER_WORK_PAUSED=true` on the dedicated service, redeployed the same image, and waited for the pause deployment to be live before issuing fresh requests. To restore the service, it removed the setting and redeployed the pinned image again. [Render environment settings](https://render.com/docs/configure-environment-variables) [Render deployments](https://render.com/docs/deploys)

## Result

On December 29, 2026 UTC, the paused worker `dep-dcpria7lk1mc73at9ba0` returned HTTP 503 with `provider_work_paused` for both a fresh graph request and a fresh PDF upload. The saved graph read and exact-request replay returned HTTP 200 and the identical version `5` payload. The lesson inventory matched the baseline.

Read-only snapshots covered every row in the meter. The before, paused and restored snapshots had identical SHA-256 checksums for 32 work records, 21 daily usage records and 9 PDF batch receipts. The trial added zero debits and retained all prior meter records. [Local trial receipt](../.proof/step26-spending-stop-result.json)

Normal synthetic mode resumed as `dep-dcprin2jnfac73flbogg`. Render confirmed the temporary flag was removed. The restored worker passed authenticated readiness, rejected anonymous readiness with HTTP 403, and served the same graph and lesson inventory.

This rehearsal covered a startup pause on one synthetic worker with zero active leases. Apply a separate ingress stop and drain workers before relying on a pause during a live rollout. The [pilot decision](step26-pilot-decision.md) records the remaining provider and budget checks.
