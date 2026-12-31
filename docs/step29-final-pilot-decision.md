# Step 29. Final pilot decision before Phase 5

**NO-GO for the invitation pilot.** Protected staging remains approved for synthetic testing. Phase 5 is ready for a separate start decision. The release policy requires Phase 5 qualification and separate approval before invitations or learner data. [Release policy](PHASE-0.md#10-progressive-release-approved) [Phase 5 acceptance criteria](ROADMAP.md#slice-7-phase-5-simplify-the-application-and-qualify-a-pilot)

| Gate | Decision based on existing evidence |
| --- | --- |
| Access, study flow and recovery | Staging passed synthetic isolation and study-flow checks. The managed restore recovered synthetic Auth, database, Storage and meter records. The exact Phase 5 release candidate still needs acceptance checks and recovery proof. [Step 23](step23-private-release.md) [Managed restore](step24-pilot-decision.md#managed-staging-restore) |
| Source quality | An independent reviewer confirmed all six required graph relationships in two synthetic PDFs. The full live study workflow still needs independent scoring across representative sources. [Step 27](step27-pilot-qualification.md#independent-source-review) |
| Pilot scope and data handling | The adult cohort, actual provider and hosting setup, and retention, deletion and recovery targets still need approval. [Step 27](step27-pilot-qualification.md) |
| Spending controls | Step 26 verified the hosted worker pause. Step 28 verified the application currency cap locally under concurrency. The pilot configuration still lacks hosted currency-cap proof. The provider billing stop remains unverified. [Step 26](step26-hosted-spending-stop.md) [Step 28](step28-provider-budget.md) |

This decision reused the existing receipts. It required no deployments, live billing checks or meter writes. All meter records were preserved.

## Suggested Phase 5 sequence

30. **Audit API contracts and loading.** Reuse the on-demand Study work. Measure request count and bytes with a large synthetic library, then close the remaining metadata, pagination and cache gaps.
31. **Qualify the release candidate on protected staging.** Reuse existing browser coverage. Fill the gaps in the keyboard and mobile failure matrix, verify account isolation and recovery on the candidate, and score representative synthetic source outputs independently.
32. **Review pilot readiness.** Record approved data handling and recovery targets, owners, capacity limits and stop conditions. Review the remaining spending-control evidence before seeking separate approval for invitations.
