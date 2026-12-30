# Step 34. Confirm the synthetic pilot setup

**GO for operator-run synthetic qualification on the existing protected Hobby stack.** The project owner chose dummy data and confirmed there is no Vercel Pro plan. Treat this as an internal, noncommercial rehearsal. Real enrollment, learner data and paid provider use remain on hold. [Phase 5 decision](step32-phase5-closeout.md) [Vercel Hobby terms](https://vercel.com/legal/terms#4-hobby-plan)

The [one-person external pilot decision](one-person-pilot-decision.md) narrows the proposed external scope to one adult using dummy data on the same protected stack. Use that record for the named owner, limits confirmation and checks before granting external access. The fictional contacts below are fixtures for the internal rehearsal.

| Item | Confirmed rehearsal setup |
| --- | --- |
| Cohort | Use the two synthetic Auth accounts to exercise the learner and second-account cases. The fictional audience is up to five opted-in adults in India evaluating a private study workflow. The country, people and scenario are test assumptions. Only authorized operators run the rehearsal. |
| Frontend | Keep the existing protected Vercel Hobby project. The project readback showed Vercel Authentication enabled for all deployments. Use individual access if a future external tester is approved. Hobby allows one external user per account through this access route, so the five-person external proposal stays on hold. [Vercel Authentication](https://vercel.com/docs/deployment-protection/methods-to-protect-deployments/vercel-authentication) |
| Backend and data | Keep `pocketprofessor-staging-api` on Render Free in Singapore and the dedicated `pocketprofessor-staging` Supabase project in Singapore. Use authenticated ingress, closed registration, account-scoped rows and private Storage. Render Free is used for preview testing. Keep restore exercises isolated from the serving project. [Render Free limits](https://render.com/docs/free) [Timed restore](step33-timed-restore.md) |
| Provider | Use the application's built-in deterministic synthetic provider. No live Gemini call is needed for this rehearsal. Revisit provider eligibility, the data-handling tier and processing locations before any learner material leaves the approved host. [Gemini API terms](https://aistudio.google.com/docs/terms) |

Use the Step 32 operating targets in the exercise. Delete active fixture data within seven days of a deletion request, keep encrypted backups for at most 30 days, and plan daily backups of Auth and PostgreSQL with separate private Storage bytes. Keep the recovery point within 24 hours and verify restoration within one business day. Leave meter records intact. Step 33 met the recovery targets for one synthetic snapshot and an isolated local restore. A recurring backup schedule and managed failover timing still need operational evidence for a real pilot. [Recovery and data handling](step32-phase5-closeout.md#data-handling-and-recovery) [Supabase backup scope](https://supabase.com/docs/guides/platform/backups)

Use these fictional contacts to rehearse who receives an alert and who can stop or restart the service. The project owner must replace them with actual people and confirm access and alert delivery before real enrollment.

| Responsibility | Suggested primary | Suggested backup |
| --- | --- | --- |
| Enrollment, stop decision and restart approval | Asha Rao, project owner | Neel Shah, deputy owner |
| Protected access, readiness checks and incident response | Mira Sen, staging operator | Dev Patel, backup operator |
| Backup health, restore verification and meter reconciliation | Riya Das, data operator | Kunal Mehta, backup data operator |

Step 35 can use this synthetic setup for scoring, accessibility and failure paths. The rehearsal skips separate quota and billing verification. Phase 6 starts on its own branch after the project owner approves the invitation pilot.
