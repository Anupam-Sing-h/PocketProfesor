# Steps 21 and 22 verification

## Step 21. Hosted browser trial remains open

The [protected Vercel build](https://pocketprofessor-staging-ixzmq8t0s.vercel.app) is deployment `dpl_CkpWXTZdZJ1pGRLt5VLgik9FH3bP` from reviewed commit `82dac53`. The first run was interrupted after it created the synthetic account and prepared the scoped allowance. Its resume found the original share link still active. The runner removed the account, and the Vercel dashboard confirmed that the exact deployment returned to **Only people with access** after the temporary link was revoked.

One authorized replacement account reached the protected app. The runner reported a Windows `PermissionError` during keyboard sign-in. It reached no upload or study action. The exception did not establish whether the input sequence or Chromium profile teardown caused the failure. The runner revoked this trial's temporary link, removed the fixture and its allowance, and verified the normal Render worker at `dep-dcpjb8rtqb8s73b1uek0`. All three frontend origins challenged anonymous requests to the app and API. The two disposable local browser profiles were also removed. [Hosted readback](../.proof/step21-replacement-result.json)

Shared usage stayed at zero on December 29 UTC. All 15 work records, 17 daily usage rows and four PDF batch receipts matched the before hashes. The final database inventory was empty and the run cost ₹0. The hosted keyboard, touch and saved-progress checks still need a passing browser run.

## Step 22. On-demand Study loading passed offline

Commits `2001bdf` and `eb08d20` on `feat/hosted-staging-preflight` contain the implementation. Home and Library get summaries. Study fetches the overview first, source excerpts on request, and decks, quiz items and chat history when their activity opens.

| Browser measurement | Before | After |
| --- | ---: | ---: |
| Home with 13 synthetic lessons | 327,226 bytes | 644 bytes |
| Library with 13 synthetic lessons | 327,226 bytes | 2,728 bytes |
| Initial Study overview | 3,645 bytes in five responses | 389 bytes in one response |

The offline Chromium run verified saved progress after reload, on-demand preview and account data disappearing on sign-out. It also confirmed that opening the previous lesson while signed out returned to sign-in. The staging deployment still runs the reviewed Phase 4 build. [Browser measurements](../.proof/step22-final-measurement/result.json) [Deployment baseline](phase4-staging-baseline.md)
