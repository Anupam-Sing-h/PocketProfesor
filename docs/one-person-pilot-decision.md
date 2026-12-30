# One-person external pilot decision

**30 December 2026. Anupam Singh approved the start.** The approval covers one supervised desktop Chrome session for one opt-in adult using supplied dummy material. Vercel protection stays enabled. [Release policy](PHASE-0.md#10-progressive-release-approved) [Step 34 setup](step34-synthetic-pilot-setup.md)

Anupam's desktop Chrome walkthrough and final checks are recorded as owner-reported evidence. Step 36 identifies the latest recorded hosted frontend and backend and the recorded daily staging ceilings. Native iOS VoiceOver coverage is deferred to a later mobile pilot. [Step 36 decision and evidence](step36-invitation-decision.md)

## Scope and ownership

| Item | Pilot plan |
| --- | --- |
| Tester and access | One opt-in adult for a noncommercial study-workflow test. Keep Vercel Authentication enabled for all deployments. After approval, grant the tester's own Vercel account access to the protected staging branch through the individual access request. Hobby permits one external user per account. Keep app registration closed and use one dedicated synthetic app account for the tester. Keep the separate isolation account under owner control. [Vercel Authentication](https://vercel.com/docs/deployment-protection/methods-to-protect-deployments/vercel-authentication) [Hobby terms](https://vercel.com/legal/terms#4-hobby-plan) |
| Hosting and data | Use the existing Vercel Hobby frontend, authenticated Render Free backend in Singapore and dedicated Supabase staging project in Singapore with private Storage. Use dummy PDFs, prompts, chats and study outputs. Ask the tester to use only supplied fixtures and dummy text. Use the deterministic synthetic provider with zero live provider calls. Keep external video submission disabled. [Step 34 setup](step34-synthetic-pilot-setup.md) |
| Capacity and billing | Anupam Singh confirmed that the usage and billing limits meet the requirements for this test. Retain the 4 MiB PDF ceiling and allow at most one active import and one generation or chat for the test account. The decision uses the owner's confirmation for the limits gate. [Operating limits](step32-phase5-closeout.md#monitoring-and-capacity) |
| Retention and recovery | Apply the seven-day active fixture deletion target on request and retain encrypted backups for at most 30 days. Back up Auth and PostgreSQL daily and include private Storage bytes separately. Use a recovery point of at most 24 hours and a recovery time of one business day. Preserve all records in all four meter tables through cleanup, a stop or recovery. [Step 32 recovery targets](step32-phase5-closeout.md#data-handling-and-recovery) [Step 33 restore](step33-timed-restore.md) |
| Monitoring and stop owner | Anupam Singh monitors protected access, signed-in reads, Render readiness, job failures, backup age and the meter ledger. Check before each test session, after any authorized release change and daily while access is open. Anupam owns access, the stop decision and restart approval. Pause the test when he is unavailable. |

Stop on exposed or cross-account data, real data submission, an unexpected provider call or charge, a missing or drifting meter ledger, or a missed recovery target. Stop if readiness or a core study flow fails twice five minutes apart. Anupam closes tester access, pauses new provider work as appropriate, and reconciles the ledger before reopening. Preserve saved work and all meter records. [Step 32 stop and restart procedure](step32-phase5-closeout.md#stop-and-restart)

## Start decision

Anupam confirmed the hosted chat, desktop accessibility, access and backup checks, and session limits. He approved starting the session. Use the protected candidate's invitation procedure for the individual tester account. [Step 36 owner confirmation](step36-invitation-decision.md#owner-confirmation-for-external-access) [Invitation procedure](pilot-hosted-release.md#how-to-invite-after-approval)
