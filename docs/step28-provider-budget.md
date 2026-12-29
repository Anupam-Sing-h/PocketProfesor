# Step 28. Application budget control

**Passed the offline application budget rehearsal.** The live provider billing-cap trial was omitted at the owner's direction. The pilot stays on hold. The [Step 26 hosted stop](step26-hosted-spending-stop.md) remains the evidence for the worker pause on Render.

## Budget behavior

`PROVIDER_SPEND_CAP_USD_NANOS` sets a cumulative gross Gemini Developer API budget in billionths of a US dollar. `0` blocks provider dispatch. An unset value preserves the current staging behavior. Before using the cap, apply the additive `20261229160000` migration to the designated project and set one budget across all its workers. Use a dedicated API credential only for those workers. Keep the separate daily usage limits in force.

The application reserves the full priced bound in the same PostgreSQL transaction as the provider-attempt debit. Parallel workers share the ledger and the transaction lock. Each retry needs a fresh reservation, and an uncertain or successful attempt keeps its full currency reservation. Reported token adjustments still apply to the existing token ledger. The currency table is append-only for the meter role. It has no automatic reset. At the limit, an attempt returns HTTP 429 with `provider_spend_limit` before the provider call. Completed replays and saved reads can use the existing read path.

| Standard text operation | Rates checked December 29, 2026 | Gross reserve |
| --- | --- | --- |
| Gemini 3.5 Flash-Lite generation | $0.30 per million input tokens, $2.50 per million output tokens including thinking. Uses the documented 1,048,576 input and 65,536 output ceilings. | $0.478412800 per attempt |
| Gemini Embedding 001 | $0.15 per million inputs, with 2,048 input tokens per item. | $0.000307200 per item per attempt |

These bounds cover the current standard text calls without priced tools, explicit caching or separate provider activity. Recheck pricing and model limits before any paid activation. Reconcile reserved amounts against provider-reported costs under an approved pilot configuration. [Gemini pricing](https://aistudio.google.com/docs/pricing) [Generation model limits](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) [Embedding model limits](https://aistudio.google.com/docs/models/gemini-embedding-001)

## Evidence

- In disposable PostgreSQL with networking disabled, three concurrent synthetic requests against a $0.956825600 cap returned 200, 200 and 429. Two substitute calls matched two request debits and two currency reservations totaling exactly the cap. The original work, daily usage and PDF batch fixture rows matched after migration and after the trial. Readiness rejected the missing migration, and the restricted role could append reservations without updating or deleting them.
- An offline retry test simulated a provider timeout. The original reservation stayed charged against the cap. A blocked retry sent no second generation call, and a blocked PDF batch left no batch receipt or provider attempt debit. An unmetered or unpriced dispatch also failed closed. All 151 backend tests passed.
- The rehearsal used a local container and substitute calls. The staging database and deployments were untouched. A provider-side dollar cap and its enforcement delay remain unmeasured. [Google Cloud spend-cap limitations](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps#limitations)
