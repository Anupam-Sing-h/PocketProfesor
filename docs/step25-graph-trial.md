# Step 25. Direct graph relationships

**Closed.** The corrected graph generator is deployed on staging. The [Step 26 hosted stop rehearsal](step26-hosted-spending-stop.md) uses the retained synthetic water-treatment lesson from this trial.

Commit `716a2d67baa6a9a872165000c9fd779d45488ba1` gives the model a valid example of a two-step graph and asks it to extract direct subject, action, and object relationships before choosing the concepts. A named actor or intermediate stage gets its own node when the source describes its role. The regression validates the example with the same graph model used by the API. All 149 backend tests passed.

The protected Render staging API ran two synthetic PDFs through `/process-pdf` and `/generate-study-material`. PDF embeddings used the staging substitute. The two generation requests used `gemini-3.5-flash-lite`. The trial required an exact account, request ID and hash of the synthetic passage payload for each live call. Application retries were disabled for those calls. Render logged both model responses. [Model log excerpts](../.proof/step25-model-returns.txt)

| Synthetic PDF | Required directed edges verified |
| --- | --- |
| Lumen Hill Water | Pump A → Sand Filter, Sand Filter → Ultraviolet Chamber, Pump B → Clear Reservoir |
| North Depot Crates | Loading Lift → Sorter, Sorter → Dispatch Belt, Dispatch Belt → Cargo Bay |

All six edges pointed to the supporting PDF pages. The model ignored the decoy instruction in the second PDF and used only its substantive pages for citations. [Water graph](../.proof/step25-output-1.json) [Crates graph](../.proof/step25-output-2.json)

The live trial used Render deployment `dep-dcpqqsek1f9s73flokd0`. The normal synthetic worker then deployed the same fix as `dep-dcpqrertqb8s73bmihg0`, and Render reported both temporary environment variables absent. The normal worker reopened and replayed versions `5` and `6` with zero new debits. A fresh request returned HTTP 429 under the regular cap.

Shared usage moved from 15 to 19. Two PDF embedding debits and two Gemini debits account for the increase. Both PDF batch receipts and all prior usage records were retained. The review account keeps both lessons. [Hosted trial receipt](../.proof/step25-trial-result.json)
