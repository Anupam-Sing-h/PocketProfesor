# Step 26. Next-phase pilot decision

The [final decision before Phase 5](step29-final-pilot-decision.md) closes Step 29 and records the proposed next steps.

**NO-GO for learner data and invitations. GO for synthetic qualification on protected staging.**

The [Step 27 qualification](step27-pilot-qualification.md) records the reviewed source evidence and candidate data route. The [Step 28 offline rehearsal](step28-provider-budget.md) verifies the application currency cap. Both preserve the pilot hold.

The [managed restore](step24-pilot-decision.md#managed-staging-restore) recovered synthetic Auth, database, Storage and meter records. [Step 25](step25-graph-trial.md) closed the missing direct graph relationship and verified six directed edges through the staging API. Those two PDFs are the scope of that live graph result. The [hosted stop rehearsal](step26-hosted-spending-stop.md) adds evidence that a paused worker can refuse fresh provider work and still serve saved material.

The application stop takes effect when the paused worker starts. For a future live rollout, block fresh work upstream before replacing workers and account for any attempts already dispatched. Before opening the pilot, verify a currency limit in the admission path using upper bounds for input, output and retries. Test a provider-side stop on the dedicated pilot project and reconcile the result with the application ledger. Google documents that its eligible service spend caps take time to enforce and overages are billed. [Render deployment lifecycle](https://render.com/docs/deploys#zero-downtime-deploys) [Google Cloud spend-cap limitations](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps#limitations)

## Next steps

27. **Qualify the proposed pilot setup.** Confirm provider and hosting eligibility for the actual intended use, participant ages and regions, and the approved data route. Agree on retention, deletion and backup recovery targets. Review source quality independently across representative synthetic material. [Prior eligibility review](step24-pilot-decision.md#provider-eligibility-and-data-handling) [Gemini API terms](https://aistudio.google.com/docs/terms)
28. **Prove the budget controls.** Exercise the application currency limit and provider-side stop on an isolated project using synthetic data under a separately approved test budget. Record dated pricing assumptions, the longest measured stop delay and how the test reconciles to the ledger.
29. **Revisit the invitation decision.** Review the evidence against the release policy and request separate approval before any invitations, learner data or paid rollout. [Approved release policy](PHASE-0.md#10-progressive-release-approved)
