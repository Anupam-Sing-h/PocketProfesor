# PocketProfessor engineering audit

**16 December 2026** · Reviewed `phase-1-security-hotfix` at `5c0061d` against the September baseline `20e7118`. This replaces the September assessment. The [roadmap](ROADMAP.md) lists proposed work. Phase numbers below refer to that revision unless marked as September criteria.

**Hold the public release. Reopen Phase 1.** The branch fixed several specific defects. The production npm audit now fails, user data has no application-level ownership boundary, and a failed regeneration can erase a working deck or quiz. A learner can also see a correct answer in the UI and lose credit when submitting it. Fix these before adding study features.

Keep Next.js, FastAPI and Supabase for now. The strongest case for continuing is a study loop where a learner can check the source of a question, return to missed concepts and see evidence of recall. The current counters cannot support that claim.

## Release decisions

| Priority | Findings | Consequence | First action |
|---|---|---|---|
| P0 | A1, A2 | Shared access to material and paid operations, outdated dependencies | Restrict exposure, establish a release baseline and patch dependencies |
| P0 | A3, A4 | Database recovery is unproven and regeneration can lose records | Capture the schema and prove replacement is atomic |
| P1 | A5, A6 | Wrong scores, invalid navigation and misleading progress | Test and repair the learner workflows before wider use |
| P1 | A7, A8 | Jobs can stall and chat can misrepresent failure as an answer | Make errors explicit and processing recoverable |
| P1 | A9, A10 | Incomplete coverage, weak citations and excessive data transfer | Measure source coverage and bound request work |
| P2 | A11, A12 | Repeated logic, drift and weak release evidence | Start CI now and remove duplication as behavior is covered |

P0 blocks exposure to real users or irreplaceable data. P1 blocks a dependable learning pilot. P2 work can be staged, except for checks needed to prove earlier fixes.

## September Phase 1 revalidation

| Original change or check | December result | Evidence and limits |
|---|---|---|
| Next.js and matching lint preset | **Release check failed** | Both are pinned to 15.5.26. New advisories affect that version. See A2. |
| Remove unused packages and carousel | Passed on branch | The manifest and Git diff confirm removal of the two JS transcript packages, carousel dependency and component, redundant label dependency and transcript declaration. |
| Remove debug endpoints and duplicate progress handlers | Passed locally | All three old paths return 404. Registered method and path pairs are unique. Only the progress router owns the progress endpoints. |
| Stop exposing flashcard tracebacks | Passed for this route | A forced exception returned generic text. Two video ingestion paths still return database exception text. |
| Repair Python pins and remove NLTK | Partial | All 16 direct pins match the environment and `pip check` passed. No lock covers the full tree. The original clean `pip-audit` criterion remains unverified. |
| Restrict client retries | Passed in simulation | Given repeated 503s, the actual client issued one generation POST, one DELETE and three GET attempts for their respective operations. |
| Limit provider retries | Passed for tested cases | Tests covered permanent 4xx errors, transient errors, connection failures, per-day quota and translation. Invalid JSON has its own retry path. No live provider test. |
| Report stream failures | Partial | A generation failure produces an error event. A retrieval exception escaped before the guarded stream began. |
| Replace retired defaults | Configuration checked | [Settings](../backend/app/config.py) use `gemini-3.5-flash-lite` and `models/gemini-embedding-001`. Both identifiers appear in Google's [model catalog](https://ai.google.dev/gemini-api/docs/models) or [lifecycle record](https://ai.google.dev/gemini-api/docs/deprecations). Account access and SDK compatibility remain untested. |
| Dashboard without 500s | Unverified | No database-backed browser run. With the database unavailable in a simulation, health returned 200 while the content list returned 500. |

The audit covers this Git revision. It does not establish which revision, environment variables or policies any host currently uses.

## Findings

### A1. Shared access and unbounded costs

[FastAPI startup](../backend/app/main.py) registers the routers without an identity check. [Database initialization](../backend/app/database.py) creates one client using the configured service key. [Content operations](../backend/app/routers/content.py#L229) list full documents and select or delete by content ID. [Chat history](../backend/app/routers/chat.py#L20) similarly scopes reads and deletion by content. A session ID groups messages but establishes no ownership.

A real [Supabase service role](https://supabase.com/docs/guides/api/api-keys) bypasses row-level security (RLS). Live grants, key type and RLS policies were not inspected. Browser origin restrictions cannot enforce ownership. Verify access through both API layers, storage and the vector search function.

The app sets no per-user spending or concurrency budget for ingestion, regeneration or chat. [Request schemas](../backend/app/models/schemas.py) place no length limit on supplied transcripts or chat messages. [YouTube extraction](../backend/app/services/youtube_service.py#L37) still accepts a session cookie from the environment. Whether a session is configured is unknown. The [video handlers](../backend/app/routers/content.py#L111) return raw database errors at lines 111 and 184.

### A2. The dependency release check has expired

`npm audit --omit=dev --audit-level=high` exited 1 against the [production lockfile](../frontend/package-lock.json). Counts are affected packages, not a count of distinct advisories. The registry suggested Next.js 15.5.31 on the audit date. Recheck the entire tree at release time.

| Locked package | Severity reported | Advisory example |
|---|---|---|
| `next` 15.5.26 | Critical | [Image optimization](https://github.com/advisories/GHSA-2464-fhr4-w9xw) |
| `source-map-js` 1.2.1 | High | [Source map handling](https://github.com/advisories/GHSA-68fv-2mgg-jv7q) |
| `semver` 7.8.5 | Moderate | [Range parsing](https://github.com/advisories/GHSA-rfgr-cjwv-66j6) |

`pip-audit` was unavailable. A separate check queried the [PyPI release JSON](https://docs.pypi.org/api/json/) for each of 89 installed distributions, excluded withdrawn entries and grouped by package. The following eight had advisories. Paths come from installed package metadata and the current [requirements](../backend/requirements.txt). They describe this environment only.

| Installed versions | Example dependency path |
|---|---|
| `urllib3` 2.6.3 | requests → urllib3 |
| `idna` 3.11, `certifi` 2026.1.4 | httpx → each package |
| `pyasn1` 0.6.4 | google-genai → google-auth → pyasn1-modules → pyasn1 |
| `multidict` 6.7.1 | supabase → yarl → multidict |
| `fsspec` 2026.2.0 | supabase → storage3 → pyiceberg → fsspec |
| `Pygments` 2.19.2 | supabase → storage3 → pyiceberg → rich → Pygments, also pytest |
| `dnspython` 2.8.0 | No path found from the direct pins. The diagnostic tool imports it. |

Advisory matches alone do not establish runtime reachability. Scan a clean, locked runtime separately from development tools. A successful `pip check` only verifies dependency consistency.

### A3. No authoritative schema or recovery proof

The [design SQL](phases/phase1-project-scaffolding.md#L651) assigns UUIDs to cards and questions. [Pydantic](../backend/app/models/schemas.py#L50) and [TypeScript](../frontend/src/types/index.ts#L16) expect integers. There is no committed migration history to resolve the disagreement. Inspect the actual item IDs, foreign keys, cascades, progress uniqueness, grants, vector dimensions, indexes and `match_chunks` definition before migrating. No backup or restore was tested. Do not infer existing row ownership from an upload timestamp or assume one account owns all historical material.

### A4. Regeneration can discard working material

[Cards](../backend/app/routers/flashcards.py#L34) and [quizzes](../backend/app/routers/quiz.py#L32) delete the old rows before building and inserting replacements. [JSON parsing](../backend/app/services/ai_service.py#L97) establishes syntax only. Both handlers accepted a mocked result containing a list with one empty object, issued the delete, returned 500 and never attempted the insert. The mock recorded calls. No real records were deleted.

A separate insert failure or overlapping requests could also leave an empty or mixed set. Validate every item before writing, activate a complete version in one transaction and retain prior versions referenced by reviews or attempts.

### A5. A correct answer can disappear and result IDs change

The [quiz callback](../frontend/src/app/study/%5Bid%5D/quiz/page.tsx#L101) retains an earlier `finishQuiz` when only the answers change. In a one-question handler simulation, selection recorded `{"42":"B"}` and evaluation received `{}`. The stale callback also affects the local fallback. That fallback can display a score that was never saved.

A separate FastAPI check submitted the correct answer for question 42 to a fake store. The response scored 100% but returned `question_id: 0`. [Evaluation](../backend/app/routers/quiz.py#L82) uses the loop position. The client uses the stored ID. Quiz responses also include correct answers and explanations before submission. Grade against a specific quiz version and return persistent question IDs.

### A6. Navigation counts as learning

In a handler simulation, two rapid Next actions moved a two-card deck to index 2. The [page](../frontend/src/app/study/%5Bid%5D/flashcards/page.tsx#L45) checks bounds before delayed updates. A stationary touch at x = 180 triggered Next because [the swipe hook](../frontend/src/hooks/use-swipe.ts) reused an old end coordinate.

Index zero starts as viewed. Later navigation increments a shared total without recording which card the learner recalled. Regeneration reuses the viewed set, and a new session can recount cards. [Progress updates](../backend/app/routers/study_progress.py#L41) read and write separately, so concurrent updates can be lost. The [dashboard](../frontend/src/app/study/%5Bid%5D/page.tsx#L248) caps totals and treats ten chat questions as completion. These indicators cannot measure mastery.

### A7. Processing and status can disagree

[Three ingestion paths](../backend/app/routers/content.py#L18) repeat extraction, chunking, embedding, storage and status transitions inside the web process. A restart can strand a row in `processing`. [Chunk insertion](../backend/app/services/vector_store.py#L6) uses `zip`, which discards unmatched items, then writes batches with no recovery checkpoint. Partial work can survive a failed attempt.

[Database initialization](../backend/app/database.py) permits startup with a missing client. The unconditional health endpoint cannot establish readiness. The [upload page](../frontend/src/app/page.tsx#L61) simulates progress with timers. [Polling](../frontend/src/hooks/use-content-status.ts) stops on a failed request and has no overall deadline. The [study error view](../frontend/src/app/study/%5Bid%5D/page.tsx#L172) guesses a quota failure even for extraction or connectivity problems.

### A8. Chat can mistake a service failure for missing evidence

[Vector search](../backend/app/services/vector_store.py#L30) returns the same empty list for a database error and a successful search with no matches. Learners can be told the document lacks an answer when retrieval failed. [Chat orchestration](../backend/app/services/rag_service.py#L44) selects the oldest ten messages, places history and document text in the system instruction, and can swallow save failures after writing a local traceback.

The [chat page](../frontend/src/app/study/%5Bid%5D/chat/page.tsx#L120) handles an explicit error event, yet a clean end of stream without `done` still creates an assistant message. The [Markdown renderer](../frontend/src/components/chat/chat-bubble.tsx#L43) allows remote images. Distinguish no evidence, service errors, incomplete answers and unsaved messages. Treat retrieved text as untrusted data and restrict remote rendering.

### A9. Long sources lose coverage and citations lose location

Both generators slice input to the first 15,000 characters. In both mocked calls, a marker just beyond the boundary never reached the prompt. A 100,000-character document can contribute at most its first 15% to either generator. No UI warns the learner.

[Chunking](../backend/app/services/chunking_service.py) normalizes whitespace before calculating offsets. A 21-character sample produced an end offset of 8. [Transcript processing](../frontend/src/app/api/process-video/route.ts) forwards flattened text without segment locations. [Chat sources](../backend/app/services/rag_service.py#L30) omit PDF page metadata. A preview cannot reliably take the reader back to the passage.

[Embeddings](../backend/app/services/embedding_service.py#L45) are sliced to 768 values. Stored rows lack explicit model and dimension provenance in the write path. Retrieval quality is unmeasured. Compare configurations on labeled material before changing indexes, models or the whole corpus.

### A10. Small views fetch large payloads

- [Home](../frontend/src/app/page.tsx#L37) downloads full library records, including raw text, then takes three. The [library](../frontend/src/app/library/page.tsx#L37) repeats the collection request while items process.
- The [study overview](../frontend/src/app/study/%5Bid%5D/page.tsx#L42) requests decks, quizzes, history and progress sequentially for counts. Content updates can repeat this work. Errors can look like absent material.
- [Next.js](../frontend/src/app/api/process-pdf/route.ts) parses and forwards multipart data. [FastAPI](../backend/app/routers/content.py#L202) reads the whole file before enforcing 20 MiB. [PDF processing](../backend/app/services/pdf_service.py) opens it twice. The README says 10 MB. [Vercel](https://vercel.com/docs/functions/limitations) documents 4.5 MB by default with a larger-body beta. The deployment setting is unknown.
- Synchronous database, model, streaming and PDF operations run inside async handlers. Slow work can delay unrelated requests. No latency or capacity benchmark was run.

### A11. Repetition and type drift raise the cost of change

There are 13 Next.js route files. Most forward requests, while video extraction, file forwarding and streaming have distinct behavior. Decide where identity and credentials belong before removing routes. The two transcript implementations, three ingestion functions, paired generators and separate retry loops each need one owner for shared rules.

Cleanup candidates include the alternative chunker and single-item embedder in `embedding_service.py`, `summarize_for_context`, `delete_chunks`, unused response types and the `count` fallback for a field absent from `GenerateRequest`. The two favicon files have identical SHA-256 hashes. [CSS](../frontend/src/app/globals.css) and [layout](../frontend/src/app/layout.tsx) both declare the same web font. Verify callers and asset references before deletion.

The client expects `content_id` on each flashcard while the server returns it on the set. The [chat page](../frontend/src/app/study/%5Bid%5D/chat/page.tsx#L115) declares source strings while the server sends objects. Suppressed hook dependencies, broad exception handlers and hand-written contracts hide runtime defects. Click-only upload controls and global keyboard shortcuts need keyboard and touch testing.

### A12. The current tests and README cannot certify a release

The [fake database](../backend/tests/conftest.py) ignores equality filters. It cannot prove isolation or even that the correct row changed. Seven older scripts share test discovery with the regression suite. [Model discovery](../backend/tests/test_models.py) imports an undeclared legacy SDK and calls it at import time. No committed frontend test command, CI workflow or database integration suite enforces the release criteria.

The [README](../README.md) describes old model defaults, NLTK, summaries and notes, inconsistent routes and the wrong upload limit. The historical phase documents are design records. A clean installation needs tested setup instructions and executable schema migrations.

## Verification record

These checks ran on the audited code with the existing local dependencies. In PowerShell, run the following from the repository root with the backend virtual environment present. The npm audit contacts the registry and its result can change.

```powershell
Push-Location backend
.\venv\Scripts\python.exe -B -m pip check
.\venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/test_routes.py tests/test_ai_retry.py tests/test_content.py tests/test_chat_stream.py
Pop-Location
Push-Location frontend
.\node_modules\.bin\tsc.cmd --noEmit --incremental false
.\node_modules\.bin\eslint.cmd src
npm.cmd audit --omit=dev --audit-level=high
Pop-Location
```

- The selected suite passed all 28 tests. Two deprecation warnings concern Starlette TestClient and Pydantic settings. TypeScript exited 0. ESLint exited 0 with unused `NextRequest` and `getName` warnings.
- A separate broader run **stubbed legacy model discovery offline**. It produced 28 passes and two async test failures in `test_api.py` and `test_yt.py`. That result does not describe an unmodified clean install. Avoid unrestricted discovery until external scripts are isolated.
- The handler simulations, mocked failure probes and package metadata checks were one-off checks. They are not committed tests. The roadmap specifies how to turn them into repeatable regression checks.

**Checks still outstanding**

These include clean installation and production build, actual deployment configuration, database policies and restore, provider credentials and quotas, real YouTube and Gemini calls, browser workflows, accessibility and concurrent load. Do not infer production incidents, successful deployment or user data loss from these local results.
