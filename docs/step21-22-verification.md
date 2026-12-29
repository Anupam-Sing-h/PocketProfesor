# Steps 21 and 22 verification

## Step 21. Passed on protected staging

The completed trial ran one synthetic PDF on December 29 UTC against [Vercel deployment `dpl_CkpWXTZdZJ1pGRLt5VLgik9FH3bP`](https://pocketprofessor-staging-ixzmq8t0s.vercel.app) from reviewed commit `82dac53`. The Windows browser signed in by keyboard and reattached to the same tab after the scoped Render worker `dep-dcpm7agae00c73954ot0` deployed. Keyboard input uploaded the PDF, flipped a card, scored 8/8 on the quiz, submitted chat, opened its saved sources, and signed out. Chromium touch input advanced the deck with a swipe at 390 × 690 pixels. A full reload kept the same lesson, 12 cards, one 8/8 attempt, and one saved chat exchange. Database readback confirmed two unique chunks, one quiz attempt and two chat messages. [Hosted result](../.proof/step21-progress-result.json) [Saved progress after reload](../.proof/step21-progress-hosted-browser/saved-progress-after-reload.png)

Cleanup removed the fixture, temporary share link and scoped allowance. The normal Render worker returned at `dep-dcpm83uc6qcc73bppl9g`. The final inventory and active lease count were empty. All three Vercel origins challenged anonymous app and API requests. Shared usage rose from five to ten synthetic provider requests. The five new debits covered four completed operations with one PDF batch receipt and 56 tokens. The before and after comparison retained prior request records and daily usage. [Cleanup and meter readback](../.proof/step21-progress-result.json)

### Windows recovery and reuse

The earlier reconnect trial verified the PDF, touch swipe and 8/8 quiz, then stopped during keyboard traversal of chat. Cleanup retained the five synthetic debits from that attempt. Commit `fbd9f47` waits for the reply and its source control before starting keyboard traversal. In local Chromium, the previous sequence failed while only the streamed text was present. With the wait, Enter opened the sources after the delayed reply completed. The completed hosted trial checked the saved-progress reload before opening citations. [Earlier closeout](../.proof/step21-reconnect-closeout.json) [Delayed source proof](../.proof/step21-chat-focus.py)

The [protected Vercel build](https://pocketprofessor-staging-ixzmq8t0s.vercel.app) is deployment `dpl_CkpWXTZdZJ1pGRLt5VLgik9FH3bP` from reviewed commit `82dac53`. The first run was interrupted after it created the synthetic account and prepared the scoped allowance. Its resume found the original share link still active. The runner removed the account, and the Vercel dashboard confirmed that the exact deployment returned to **Only people with access** after the temporary link was revoked.

One authorized replacement account reached the protected app. The runner reported a Windows `PermissionError` during keyboard sign-in. It reached no upload or study action. The exception did not establish whether the input sequence or Chromium profile teardown caused the failure. The runner revoked this trial's temporary link, removed the fixture and its allowance, and verified the normal Render worker at `dep-dcpjb8rtqb8s73b1uek0`. All three frontend origins challenged anonymous requests to the app and API. The two disposable local browser profiles were also removed. [Hosted readback](../.proof/step21-replacement-result.json)

Shared usage stayed at zero in that attempt on December 29 UTC. All 15 work records, 17 daily usage rows and four PDF batch receipts matched the before hashes. The final database inventory was empty and the run cost ₹0.

The next attempt passed keyboard sign-in on the same protected Vercel deployment. It lost its DevTools connection during the Render deployment wait, before any PDF upload. Cleanup and readback confirmed an empty fixture inventory, the same 36 meter records, zero new requests and the normal worker at `dep-dcpjjomk1f9s73f1fjpg`. [Staging trial readback](../.proof/step21-windows-result.json)

Commit `7746e9b` fixes profile teardown on Windows. A local locked-file reproduction returned Windows error 32 with the old cleanup. The new cleanup waited for the handle to close, removed the profile and left the original browser error visible. Commit `d83c4f9` lets the runner reconnect to the same tab after the deployment wait. The local Chromium check verified the same document and session storage and restored keyboard control after 75 seconds without a DevTools connection. [Windows cleanup reproduction](../.proof/step21-windows-repro.py) [Local DevTools check](../.proof/step21-devtools-repro.py)

Commit `76ceafb` shares the saved-progress check across offline and hosted runs. It checks the same lesson route, confirms a new document loaded, and reads the saved deck, quiz and chat totals again. Take the staging ledger snapshots before and after a scoped run. Keep the dedicated synthetic configuration, revoke temporary access and allowances at the end, and retain the meter history. [Reusable browser check](../scripts/study_flow/run.py) [Final offline browser result](../.proof/step23-citation-final-browser/result.json)

## Step 22. On-demand Study loading passed offline

Commits `2001bdf` and `eb08d20` on `feat/hosted-staging-preflight` contain the implementation. Home and Library get summaries. Study fetches the overview first, source excerpts on request, and decks, quiz items and chat history when their activity opens.

| Browser measurement | Before | After |
| --- | ---: | ---: |
| Home with 13 synthetic lessons | 327,226 bytes | 644 bytes |
| Library with 13 synthetic lessons | 327,226 bytes | 2,728 bytes |
| Initial Study overview | 3,645 bytes in five responses | 389 bytes in one response |

The offline Chromium run verified saved progress after reload, on-demand preview and account data disappearing on sign-out. It also confirmed that opening the previous lesson while signed out returned to sign-in. The staging deployment still runs the reviewed Phase 4 build. [Browser measurements](../.proof/step22-final-measurement/result.json) [Deployment baseline](phase4-staging-baseline.md)
