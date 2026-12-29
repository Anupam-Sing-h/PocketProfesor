# Step 33. Timed restore of the Phase 5 candidate

**Passed on 29 December 2026.** A fresh, isolated local Supabase stack restored the protected staging snapshot and passed readback in 52.746 seconds. It ran the exact candidate backend image `sha256:b208cc6c9b2a15020f53b522a2c1db6f7fc36c95376d0fe2fde97c6755ffbcb3` from `e6c3171149207e37455f74616dd8ca52795ad102`. Docker shared only loopback between the temporary services. The hosted staging deployment and the earlier managed restore project stayed in place. [Candidate](step31-staging-qualification.md) [Prior managed restore](step24-pilot-decision.md#managed-staging-restore)

The TLS-verified read-only snapshot began at 19:17:00 UTC and captured 18 tables, all eight migration records and the private PDF in 12.014 seconds. The successful drill began at 19:23:08 UTC, 368 seconds after the recovery point. It met the 24-hour recovery-point and one-business-day recovery-time targets for this synthetic drill. These timings cover local startup, restore and readback. Managed project provisioning and failover timing remain unmeasured. [Capture receipt](../.proof/step33-capture-result.json) [Recovery targets](step32-phase5-closeout.md#data-handling-and-recovery)

- Both synthetic accounts signed in with fresh Supabase Auth sessions. The owner's original password worked. The second account received a temporary password only on the isolated target after the Auth table checksums matched. Active sessions were omitted and registration stayed closed.
- The exact backend read the owner's Library and four saved study kinds. Citations resolved. The other account could not see the lesson in Library and received 404 for each saved kind. Anonymous reads were denied.
- The Storage API recovered the PDF bytes with the same SHA-256. The bucket stayed private, and anonymous and ordinary signed-in direct downloads failed.
- The restricted meter role matched all four table counts and checksums before and after app verification. The hosted source readback agreed with Step 31 under its original PostgreSQL output settings. Using the same explicit float formatting on source and target also matched the restored work-table checksum. [Restore and meter receipt](../.proof/step33-restore-result.json)

| Meter table | Rows restored |
| --- | ---: |
| `work` | 32 |
| `daily_usage` | 21 |
| `pdf_batch_attempts` | 9 |
| `provider_spend_reservations` | 0 |

The exercise made no hosted writes. It retained the encrypted snapshot outside Git and removed the disposable containers. No quota or billing checks were run. The result supports the synthetic rehearsal. Learner-data invitations and Phase 6 still require separate pilot approval.
