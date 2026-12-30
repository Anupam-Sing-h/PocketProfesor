# Step 36. One-person pilot readiness evidence

**30 December 2026. External access remains on hold.** The checks below use dummy data and follow the order in the [one-person pilot plan](one-person-pilot-decision.md).

## 1. Screen reader and manual accessibility

Ran signed portable NVDA 2026.3.3 with Chrome on Windows and the local production build `a4334f77-764c-42b2-8cfa-9ddb475be015-a7b7c824bd1848d5b3eae9bb3155fc5ea60b4ee1206e04641673e5ed7c0075de`, which contains the Step 35 fixes from `d7a8c02`. NVDA announced the email and password fields, PDF picker, selected filename, offline upload error and session expiry with sign-in guidance. It announced the flashcard question and state, quiz completion, chat progress, incomplete reply, completed reply and a source passage. The Chrome accessibility tree exposed named mobile Library tabs and the selected PDF panel. Keyboard checks confirmed focus returned from chat history and from the delete confirmation. The dummy PDF resumed the same import after interruption. Lost quiz and flashcard responses and the interrupted chat recovered their saved results. [Step 35 baseline](step35-synthetic-qualification.md#accessibility-and-failure-paths) [NVDA release](https://www.nvaccess.org/post/nvda-2026-3-3/)

The two runs produced 24 axe scans with zero reported violations. Manual contrast review is still open for Home, the ready lesson, offline upload, flashcards and chat history. The open quiz and chat-history dialogs also need a full manual tab-cycle check for axe's hidden-focus flags. The chat History button's control points to the drawer while it is open. Keep the closed-state ARIA review open until it is checked on the pilot build. Direct NVDA coverage was partial for Library selection announcements and study material reading. VoiceOver and Safari on iOS were unavailable in this session. Repeat the open checks on the exact hosted pilot build.

## 2. Source-specific study outputs

Seeded two two-passage dummy lessons in disposable local PostgreSQL. The coordinate lesson asks learners to plot `(3, 2)`. The water-filter lesson asks them to order a coarse screen and a fine sand bed and explain clog prevention. The browser proxy submitted all seven generation types per lesson to FastAPI using the deterministic provider. The notes, schedule, mind map and graph all reopened with the same saved payload. The test fixture's daily request ceiling was raised from 5 to 20 for this run. There were zero live provider calls or spend reservations. [Step 35 scoring rubric](step35-synthetic-qualification.md#independent-source-scoring)

| Output | Independent finding |
| --- | --- |
| Notes | Preserved both source passages in each lesson under numbered headings. |
| Schedule | Both schedules respected the two 15-minute sessions and fixture dates. They repeated generic recall instructions and omitted the requested plotting and filter practice. |
| Mind map | Repeated passages at multiple levels under generic topic labels. |
| Knowledge graph | Omitted how the two axes combine to plot a point and how the coarse screen protects the downstream sand bed. |
| Flashcards, quiz and chat | All 24 cards, 16 quiz questions and two replies were placeholders with the same text across the two lessons. None of those 42 items addressed its source. |

The eight citation-bearing outputs scored 24/24 accurate units and 26/26 supported citations under Step 35's complementary-evidence rule. The reviewer found no fabricated facts or citations in that subset. Requiring every citation to support its whole unit independently would yield 22/26. The source-usefulness gate failed.

## 3. Hosted readiness

| Check | Observed result |
| --- | --- |
| Build and protection | The staging alias serves Vercel deployment `dpl_36TPL9gJ4CvxhjnwiZqpC8xxRtnU`, revision `e6c3171149207e37455f74616dd8ca52795ad102`. Vercel Authentication is on for all deployments. All eight anonymous app and API requests returned an authentication redirect. The hosted revision predates the local accessibility fixes. [Step 31 candidate](step31-staging-qualification.md) |
| Render and saved reads | Render reports live deployment `dep-dcpv9at6e07s73f48pj0` with the Step 33 backend image, digest `sha256:b208cc6c9b2a15020f53b522a2c1db6f7fc36c95376d0fe2fde97c6755ffbcb3`. Readiness returned 200 with the existing authenticated ingress and 403 without it. A fresh synthetic session read the same stored graph twice. The local browser run verified recovery after an interrupted chat reply. [Timed restore](step33-timed-restore.md) |
| Isolation and meters | A second, disposable synthetic account signed in, saw an empty Library and received 404 for the owner's graph and citation. Direct private PDF reads were denied for anonymous, owner and second-account sessions. Registration was closed, both test sessions were signed out, and the disposable account was removed. Supabase readback showed two retained Auth users, one private Storage object and the baseline counts of 32 work rows, 21 daily usage rows, nine PDF batch rows and zero spend reservations. |
| Backup coverage | The Step 33 encrypted snapshot covered Auth, PostgreSQL and private Storage and was 11.06 hours old during this check. The Supabase management API listed zero managed backups. Step 33's 52.746-second isolated restore still applies to the hosted image and eight migrations. Daily recurrence and a separate private Storage copy for each recovery point still need operational evidence. [Step 33 receipt](step33-timed-restore.md) [Supabase backup scope](https://supabase.com/docs/guides/platform/backups) |
| Access and monitoring | Vercel showed only team members on the staging branch access list. The account-wide Hobby slot is still unconfirmed. Render inherits failure-only workspace notifications. Vercel project Alerts prompt for Pro. Alert delivery to Anupam and the access-revocation procedure remain untested. |

The checks changed no deployment settings, granted no external access and ran no live billing or provider checks. The owner-confirmed limits in the pilot plan still apply. Local receipts are under `.proof/step36/`. The disposable fixtures were removed and the hosted meter records were retained.
