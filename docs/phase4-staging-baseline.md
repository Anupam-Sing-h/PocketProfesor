# Phase 4 staging baseline

The reviewed frontend is committed at `82dac53c94940d11f9107661288dd5a098790448`. All 16 changed files matched the Step 18 upload directory before the commit. The staging upload fingerprint was `a384639c4f66e879760e7aa92a780373492339a5f3824cf069b414aada3fdc59`.

| Item | Verified deployment |
| --- | --- |
| Canonical frontend | [PocketProfessor staging](https://pocketprofessor-staging.vercel.app) |
| Vercel deployment | [Protected build](https://pocketprofessor-staging-ixzmq8t0s.vercel.app), `dpl_CkpWXTZdZJ1pGRLt5VLgik9FH3bP` |
| Render after the trial | `srv-dcldj361egvs73clgkl0`, deployment `dep-dcpb9jvlot8c73cvao7g` |

The live API trial used one synthetic PDF and recorded two chunks, a 12-card deck, an 8/8 quiz score, and one chat exchange. Replays kept the saved records and debits. An unbound request returned 429. Cleanup removed the fixture and the temporary allowance and retained the meter ledger. The live Vercel browser check reached sign-in. The complete UI workflow ran offline in Chromium. [Step 18 closeout](../.proof/step18-closeout.md) [Verified proof bundle](../.proof/20261228T191525Z-phase4-step18-verified/verdict.md) [Step 19 decision](../.proof/phase4-step19-go-no-go.md)

The proof files are local workspace records. The release workflow runs the [offline browser regression](../scripts/study_flow/run.py) in CI. The regression stops the disposable API worker after saving the first PDF batch, resumes the same upload after a browser refresh, drops a saved quiz response, and cuts off the chat completion event. It checks that retries reuse the request IDs and that PostgreSQL retains one quiz attempt, one chat exchange, two unique chunks, and the original usage debits. The database, Auth gateway, and API container run with networking disabled. CI installs the locked dependencies before running the fixture. [Release workflow](../.github/workflows/release.yml)
