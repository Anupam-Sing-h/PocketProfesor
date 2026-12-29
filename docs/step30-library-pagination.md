# Step 30. Library pagination and private views

Phase 5 starts at Step 29 commit `6075d76` on `feat/phase-5-integration-polish`. This step builds on the [Step 22 on-demand Study work](step21-22-verification.md#step-22-on-demand-study-loading-passed-offline).

Library now requests 24 summaries at a time. The API supports literal title search and source filtering across the signed-in account's library. The cursor orders by creation time and lesson ID so lessons with the same timestamp appear in a stable order. The new endpoint exposes summary fields only. Home keeps its three-summary request and the Study overview keeps one aggregate response. The existing summary route remains available for deployed callers. When qualifying the candidate, apply migration `20261229170000`, deploy the backend, then deploy the frontend.

Pages refetch after deletion, and an emptied last page returns to the previous cursor. Changing filters resets pagination and aborts superseded requests. Signing out or changing sessions discards the account's view. If a signed-in document returns from the browser's back/forward cache, it reloads before showing data.

## Offline verification

Chromium drove the production-built frontend through the local FastAPI and PostgREST services against 1,205 synthetic lessons. The existing unpaged endpoint supplied the baseline on the same fixture. Sizes are decoded API response bodies.

| View | Requests | Bytes | Returned data |
| --- | ---: | ---: | --- |
| Library before pagination | 1 | 249,846 | 1,205 summaries |
| Library first page | 1 | 5,086 | 24 summaries and a next cursor |
| Home | 1 | 636 | 3 summaries |
| Initial Study overview | 1 | 389 | Lesson metadata and progress aggregates |

The browser traversed tied timestamps without duplicate cards across the first two pages, returned to the first page, and found the oldest lesson with a literal `%_*` search. It verified source filtering, deletion and replacement of the removed card, a reload after a simulated back/forward cache restore, and sign-out followed by sign-in to a second account. The initial Study response contained no source body, deck or chat history. The four seeded meter table fingerprints matched after the run. Staging retained all its records.

The backend suite passed 151 tests and the frontend suite passed 89. TypeScript, targeted ESLint and the offline frontend production build passed. [Reusable browser proof](../scripts/study_flow/library.py) [Local result](../.proof/step30-proof/result.json)
