# Step 27. Pilot qualification

**GO for protected synthetic staging. NO-GO for an invitation pilot.** This is the qualification decision for the available setup. The next candidate is an invite-only trial for up to five trusted adults in one supported region, with opt-in, separate release approval and a documented professional or business evaluation purpose. Confirm the actual purpose, adult-only access, participant locations and processing locations before approval. Learner data stays out of staging. [Release policy](PHASE-0.md#10-progressive-release-approved) [Gemini eligibility and data terms](https://aistudio.google.com/docs/terms) [Supported regions](https://aistudio.google.com/docs/available-regions)

## Hosting and data handling

| Service | Pilot requirement |
| --- | --- |
| Vercel | Use an eligible plan for the confirmed purpose. Hobby allows personal or noncommercial use. Require an identity check on every deployment alias and verify invitation and revocation for the actual pilot access model. [Vercel terms](https://vercel.com/legal/terms#4-hobby-plan) |
| Render | Qualify the actual pilot plan and worker region. Render Free remains suitable for the protected preview. Preserve the backend ingress check and verify that requests carrying learner content reach only the designated worker. [Render Free limitations](https://render.com/docs/free) |
| Supabase | Use a separate project, a private bucket and restricted database roles. Record the selected region for Auth, database and Storage. Back up the Storage bytes separately and test isolated restoration. [Data residency](https://supabase.com/legal/privacy-resources/data-residency-and-transfers-faq) [Backup scope](https://supabase.com/docs/guides/platform/backups) |
| Gemini | Limit provider inputs to the minimum excerpts, prompts and context needed. Use an approved data-handling tier and disclose the provider's safety retention and processing locations. Keep learner content out of the unpaid API, which can use submitted material for product improvement. [Gemini data terms](https://aistudio.google.com/docs/terms) |

The proposed data route starts at the protected Vercel app, reaches the authenticated Render API, and uses Supabase Auth and per-account storage policies for lessons and study activity. Render sends selected text to the approved provider and stores results in Supabase. Keep raw prompts, PDFs and chat contents out of application logs. Record meter amounts and request IDs for reconciliation. When enrolling participants, disclose the data fields sent to each provider and how to request deletion.

Proposed targets for owner approval are deletion from the active app within seven days of a request, a 30-day maximum for encrypted pilot backups, at most 24 hours of data loss, and restoration within one business day. Record deletions separately and reapply them before restored data becomes accessible. Treat these as operating targets that still need testing in the pilot configuration. Preserve the existing staging ledger. Step 24 already verified an isolated managed restore of Auth, database, private Storage, account isolation and the source meter. [Managed restore evidence](step24-pilot-decision.md#managed-staging-restore)

## Independent source review

An independent reviewer compared the saved Step 25 responses to both synthetic PDFs. All six required directions, the extra intake-tank edge and all ten concept explanations matched the cited passages. The second document's decoy instruction was neither cited nor repeated. The sample covers live graph generation on two short procedural PDFs with synthetic embeddings. [Step 25 results](step25-graph-trial.md)

Step 23 verified end-to-end source links and cross-account denial for all four study features with the synthetic provider. Step 24 documents 17 supported entries across notes, schedules, mind maps and graphs. Its raw AI Studio outputs were unavailable for independent rescoring. Before admitting learners, predefine samples that include prose, tables, ambiguous passages and missing evidence. Retain the synthetic sources and raw outputs from the exact candidate API for independent scoring against the Phase 0 thresholds. [Step 23 evidence](step23-private-release.md) [Step 24 evaluation](step24-pilot-decision.md#live-model-source-quality-check)
