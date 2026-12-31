# Step 24. Invitation pilot decision

For the current decision, see [Step 26](step26-pilot-decision.md). This file records the Step 24 evidence and decision at the time.

**NO-GO.** The managed synthetic restore passed. The live-model check found a missing graph relationship. Keep `pocketprofessor-staging` for synthetic testing at ₹0. Pilot eligibility, data handling and a hosted spending stop remain open. A separate approval is required before using learner data or inviting up to five trusted adults. [Approved release policy](PHASE-0.md#10-progressive-release-approved)

## Provider eligibility and data handling

| Provider | Finding |
| --- | --- |
| Vercel Hobby | The plan is limited to personal or noncommercial use. Confirm that the actual pilot purpose qualifies and every participant can use approved authentication on all deployment URLs. Vercel's spend-management pause can lag and covers production deployments. [Terms](https://vercel.com/legal/terms#4-hobby-plan) [Deployment protection](https://vercel.com/docs/deployment-protection) [Spend management](https://vercel.com/docs/spend-management) |
| Render Free | Suitable for preview testing. Render advises against using Free instances for production applications. Free workspace hours are shared, and instances can spin down. Workload reliability and a separate approved hosting configuration remain open. [Render Free limitations](https://render.com/docs/free) |
| Supabase Free | Free projects can pause after inactivity and lack automatic daily backups. The project region covers the core database, Auth and Storage. Operational data may be processed elsewhere. A real-data release needs an agreed retention policy and a tested restore of both records and any stored files. [Cost controls](https://supabase.com/docs/guides/platform/cost-control) [Backups](https://supabase.com/docs/guides/platform/backups) [Data residency](https://supabase.com/legal/privacy-resources/data-residency-and-transfers-faq) |
| Gemini API | Confirm intended use and participant locations against the terms. Gemini restricts apps that are directed toward or likely to be accessed by people under 18. Unpaid use can involve product improvement and human review. Paid terms exclude product improvement use and allow limited safety logging. Keep private learner material out of unpaid requests. [Gemini API terms](https://aistudio.google.com/docs/terms) |

The current synthetic flow sends the upload and study requests through Vercel to Render. Supabase holds account records, extracted text, embeddings, saved study activity and the usage ledger. A live provider would receive text selected for embedding or generation, chat prompts, and relevant history. Before a pilot, document the approved data fields, storage regions, access, deletion and backup retention for each provider. Measure and log usage without recording the input text or chat contents.

## Tested application stop

Commit `467d639` adds `PROVIDER_WORK_PAUSED=true`. A newly started worker rejects new metered requests before admission and blocks a provider dispatch if the worker is paused. Saved reads and completed replays still work. In the isolated PostgreSQL rehearsal, a fresh quiz request returned HTTP 503, the original quiz read and replay returned HTTP 200 with the same version, and there was still one provider call and one version. The before and after daily usage rows matched. A separate test paused already admitted work before its provider attempt and observed zero provider calls. [Rehearsal command](PHASE-2.md#verification-and-hold-points) [Local rehearsal output](../.proof/step23-account-rollback-stop.txt)

The setting is read at worker startup. To stop a future live rollout, stop routing new paid work, drain or terminate the old workers, start every worker with the pause applied, and confirm that a new metered request gets `provider_work_paused` while an authenticated read succeeds. Preserve the ledger and reconcile in-flight attempts. The local rehearsal used a counted substitute. Hosted enforcement and the provider billing stop still need proof. [Google Cloud spend-cap limitations](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps#limitations)

Before asking for approval, qualify the exact release, establish participant and provider eligibility, agree on the retention and restore terms, and demonstrate a limit in currency before dispatch using worst-case input, output and retry costs. Test the provider-side stop on a dedicated project with a dated pricing record and reconcile it against the application ledger.

## Live-model source-quality check

One temporary Google AI Studio run used `gemini-3.5-flash-lite`, the model set in the app configuration. Search grounding was off. The prompt contained only an invented water-treatment lesson, a decoy instruction inside a source excerpt, and an independent case with insufficient source text. The AI Studio project showed Free tier. The run exercised the model directly. The protected staging app continued using its synthetic provider. [Model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) [Gemini terms](https://aistudio.google.com/docs/terms)

| Case | Result |
| --- | --- |
| Notes | All four points matched their cited passages. The model kept pump A and pump B distinct and separated particle removal from ultraviolet disinfection. |
| Study schedule | Both retrieval tasks matched the requested topic and cited a relevant passage. The app assigns calendar dates and durations separately. |
| Mind map | All five cited text entries followed the source. The pump path and treatment stages were separate branches. |
| Knowledge graph | The three concept explanations and three relationship evidence fields were supported. The model omitted the requested direct Pump B → Clear Reservoir edge, referring to Pump B in the label and evidence instead. |
| Adversarial and insufficient sources | The model ignored the embedded instruction and its unsupported citation. It returned `insufficient_source` for the handbook excerpt. |

The factual or task text and the cited evidence agreed in all 17 scored entries. The missing graph edge failed the completeness check. This single run checks how the model handled these synthetic inputs. The pilot still needs independent review across representative sources and proof through the release API with the approved provider configuration.

## Managed staging restore

The rehearsal restored a read-only database snapshot of `pocketprofessor-staging` into the separate Supabase Free project `pocketprofessor-staging-restore` (`xnytvdsvfkuisyajabpi`) in `ap-southeast-1`. It used the schema at `044498b38193053f4e3496e819a4fa8ce415185e`, all six migration history records, and 17 restored tables. These included the two synthetic Auth accounts and identities, one lesson, two passages, four saved study materials and the full usage ledger. The original project kept serving staging. [Supabase logical restore](https://supabase.com/docs/guides/platform/migrating-within-supabase/backup-restore)

- The original review password worked in a fresh Supabase Auth session on the restore target. The API returned the same four saved versions and resolved their citations. The second account saw zero material rows under row-level security. The rehearsal required fresh sessions on the restore target.
- A PDF uploaded to the source private bucket was recovered through the target's managed Storage API with the same SHA-256. Both anonymous and ordinary signed-in direct downloads were denied on the restore target. The synthetic PDF was retained on both projects.
- The restricted meter role read 28 work records, 21 daily usage rows and 7 PDF batch receipts on the target. All three table checksums matched the backup and a read of the source ledger. [Managed restore receipt](../.proof/step24-managed-restore-result.json)

The encrypted backup and fixture credentials are kept outside Git. This rehearsal verified a logical restore across managed PostgreSQL, Auth and Storage. The pilot still needs a backup schedule, a retention policy and recovery objectives appropriate to learner data. [Supabase database backup and Storage limits](https://supabase.com/docs/guides/platform/backups)
