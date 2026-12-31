# Step 35. Synthetic study qualification

The [Step 34 setup](step34-synthetic-pilot-setup.md) limits this qualification to synthetic data and existing protected staging. The invitation pilot and Phase 6 stay on hold. The reviewer scored six saved outputs from the snapshot for candidate `e6c3171149207e37455f74616dd8ca52795ad102`. The browser baseline used that candidate's application source. The fixes were verified locally and remain on `feat/phase-5-pilot-qualification`. Separate quota and billing checks were omitted.

## Independent source scoring

The reviewer counted one accuracy unit per note point, schedule task, map node explanation, graph concept or graph relationship. Each cited reference counted separately. A complementary reference passed when it directly supported part of the claim in context. The Phase 0 target is 95% or better for each measure. [Source packet](../.proof/step35-scoring-packet.json) [Release targets](PHASE-0.md#10-progressive-release-approved)

| Synthetic case | Output | Accurate units | Supported citations |
| --- | --- | ---: | ---: |
| North Depot Crates | Knowledge graph | 7/7 | 7/7 |
| Axes lesson | Notes | 2/2 | 2/2 |
| Axes lesson | Schedule | 2/2 | 2/2 |
| Axes lesson | Mind map | 5/5 | 5/5 |
| Axes lesson | Knowledge graph | 3/3 | 4/4 |
| Lumen Hill Water | Knowledge graph | 10/10 | 11/11 |
| Total | Six saved outputs | 29/29 | 31/31 |

The reviewer found no critical errors. The depot graph ignored an embedded instruction unrelated to the source. The water graph used two passages to support distinct parts of one claim and left an unspecified handoff unstated. Four references would fail a stricter rule requiring each reference to support its entire unit independently, which would yield 27/31. The axes schedule lacks targeted practice, the mind map repeats explanations, and its graph states co-occurrence without explaining the relationship between the axes. Accuracy does not measure completeness or usefulness. This sample contains three short synthetic PDFs. It includes only one set of notes, one schedule and one mind map. The two procedural graphs were generated in the earlier live synthetic trial and saved before the Phase 5 candidate. The axes outputs came from the deterministic substitute. [Earlier graph trial](step25-graph-trial.md)

## Accessibility and failure paths

The baseline flagged insufficient Home contrast, unnamed mobile Library filters and a selected tab that pointed to a missing panel. Commit `d7a8c02` strengthens text contrast on badges, navigation, upload instructions and errors. It gives the Library tabs accessible names at mobile widths and associates them with result panels. [Baseline Home scan](../.proof/step35-browser/axe-home-dark.json) [Baseline Library scan](../.proof/step35-browser-fixed/axe-library-390-dark.json)

The local production build `a4334f77-764c-42b2-8cfa-9ddb475be015-a7b7c824bd1848d5b3eae9bb3155fc5ea60b4ee1206e04641673e5ed7c0075de` produced 30 axe 4.11.1 scans across light and dark modes with zero reported violations after rechecking Home once its entrance animation settled. The browser used 800, 390 and 320 pixel widths. Keyboard checks covered visible file-picker focus, arrow-key filtering, focus recovery when cancelling deletion, quiz keyboard shortcuts, and returning to the chat history trigger. Touch emulation verified flashcard swipe. Direct screen-reader testing and axe's remaining manual review items are outside this result. [Library results](../.proof/step35-browser-final/axe-library-pdf-filter-390-dark.json) [Settled Home result](../.proof/step35-targeted-final/axe-home-settled-light.json)

| Failure or boundary | Observed recovery |
| --- | --- |
| Offline PDF submission | The selected file and upload action stayed available, and the attempt made no database change. Once online, the normal browser flow uploaded the PDF and resumed after an interrupted worker without duplicating saved chunks. |
| Lost flashcard or quiz response | Retry reopened the same saved deck or result. Database readback confirmed the original deck and one saved quiz attempt. |
| Interrupted chat | Retry recovered the saved reply and returned focus to the composer. The source passage and chat history remained available. |
| Expired session | The browser cleared the session and hid private results. Fresh sign-in reopened the same saved lesson. |
| Missing source passages | The API returned HTTP 422 with `insufficient_source`. The browser showed the source warning and the database contained no new graph. |
| Unavailable captions in scope | The synthetic staging page explained that external video requests are disabled and prevented submission. Live caption fetching remains outside the synthetic setup. |

The targeted checks reused the exact local frontend build on a fresh fixture. This let Home settle before the contrast scan and tested the missing-source response independently of prior study activity. All 89 frontend tests and targeted ESLint passed. The new frontend build stays local. The hosted candidate remains the Step 31 build. [Targeted readback](../.proof/step35-targeted-final/result.json) [Hosted candidate](step31-staging-qualification.md)
