# Step 24. Invitation pilot decision

**NO-GO.** Keep `pocketprofessor-staging` for synthetic testing at ₹0. The private-release qualification has open product and operational requirements. The original approval requires a separate decision before using learner data or inviting up to five trusted adults. [Approved release policy](PHASE-0.md#10-progressive-release-approved)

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
