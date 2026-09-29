# PocketProfesor — Code Audit

- **Date:** 2026-09-29
- **Revision audited:** `20e7118` (main)
- **Scope:** code quality, readability, performance, architecture, security; dead, redundant and repetitive code; viability.
- **Mode:** audit only. No code was changed.

## Verdict

The project is worth continuing, but not in its current shape and not as a generic "upload → flashcards" app. The stack (Next.js, FastAPI, Supabase/pgvector, Gemini) is still mainstream. What went stale is the version pins, model IDs and defaults: a fresh clone doesn't run today.

The code is small (~1.5k backend lines, ~3.3k frontend lines, not counting the generated shadcn components). About 800 of those ~4,800 lines are dead, shadowed, pass-through boilerplate, or a second copy of something that exists elsewhere. Fix it in place rather than rewriting.

The harder problem is the product: NotebookLM already does flashcards and quizzes, so the app needs an angle NotebookLM doesn't cover (section 8).

---

## 1. Broken right now

1. **A fresh clone doesn't run.**
   - The model defaults in `config.py`, `.env.example` and the README have been shut down: `gemini-2.0-flash` (June 1, 2026) and `text-embedding-004` (January 14, 2026). `models/text-embedding-001` in the README isn't a real model ID.
   - The local `.env` only works because it uses `gemini-2.5-flash` (now limited to accounts that used it before) and `gemini-embedding-001`. Meanwhile the error screen tells visitors to "clone the project and use your own Free Gemini API Key".
   - `requirements.txt` can't install from wheels on Python 3.13 (the local version): pydantic-core 2.16.3 and PyMuPDF 1.24.1 have no 3.13 builds.
   - The venv has drifted from the pins: FastAPI 0.133 vs the pinned 0.110, pydantic 2.12.5. `nltk` and `pytest` aren't installed; `google-generativeai` and `dnspython` are installed but not listed.
   - There's no schema or migration in the repo. The only SQL (`docs/phases/phase1`) gives flashcards and quizzes UUID ids, but the Pydantic models expect `int`. The screenshots show those features working, so the live database matches none of the schemas in the repo.
2. **Flashcards and quizzes only see the first 15,000 characters.** Both routers do `raw_text[:15000]`, commented "Gemini context limit safeguard". That's under 1% of a 1M-token context window. A one-hour lecture's quiz covers roughly its first 15 minutes, and nothing tells the user.
3. **The quiz drops the last answer.** `handleNextQuestion` is a `useCallback` with deps `[quiz, currentIndex]`, and the lint rule that would catch this is disabled.
   - On the final question it calls an outdated copy of `finishQuiz` whose `answers` doesn't include that last answer.
   - The server marks it wrong and saves that as the best score.
   - The README screenshot (3/8) ends in a red dot — consistent with the bug, though not proof.
4. **Chat memory never gets past the session's first 10 messages.** The history query sorts oldest-first, then applies `limit(10)`.
5. **Study progress is defined twice and broken.**
   - `content.py` and `study_progress.py` register the same routes. `content.py` is registered first and wins (confirmed by listing `app.routes`).
   - Its GET uses `.single()`, which raises when there are zero rows. Every item without progress returns a 500, the client retries twice, and the dashboard waits ~3 s before the progress section settles.
   - The metric is meaningless: card 0 is never counted, the counter keeps growing across sessions and regenerations, and increments aren't atomic.
6. **Flashcards crash and misfire.**
   - `handleNext` checks an outdated `currentIndex` and only increments inside a 150 ms `setTimeout`. Holding → or tapping Next twice quickly near the end pushes the index past the deck.
   - `FlipCard` then reads an undefined card. There's no `error.tsx`, so the whole page dies.
   - `useSwipe` only updates `touchEndX` on touchmove, so a plain tap counts as a swipe. On a phone, tapping a card to flip it usually also jumps to the next card.
7. **Jobs can hang forever, and error messages are wrong.**
   - Ingestion runs in FastAPI `BackgroundTasks` inside the web process. Any restart, redeploy or crash mid-job leaves the item in `processing`; the dashboard and library poll it indefinitely with no retry button.
   - Going the other way, one failed status poll turns into a permanent `error`. The error card always blames the "Gemini Free Tier Limit"; scanned PDFs fail with that same wrong message.
8. **Chat fails silently.**
   - `rag_chat_stream` has no error handling. When Gemini fails mid-stream (`error.log` has several 503 "high demand" traces), the connection just drops. No error reaches the client, and the question is saved without an answer.
   - `search_similar_chunks` swallows errors and returns an empty list. A broken vector search shows up as the bot saying the content doesn't cover the question.
9. **The PDF size limit is wrong everywhere.**
   - The UI and backend say 20 MB and the README says 10 MB, but on Vercel uploads go through a function capped at 4.5 MB.
   - The backend only checks the size after `await file.read()` has already loaded the whole file into memory.
10. **Smaller visible bugs (some in the README screenshots):**
    - On the dashboard, the thumbnail (`<Image fill>` inside a wrapper without `relative`) covers the whole card and hides the transcript preview.
    - The chat's `prose` classes do nothing because `@tailwindcss/typography` isn't installed, so lists render without bullets.
    - Answers cite "(Source 1, Source 2)" but the source chips aren't numbered.
    - The chat trash icon deletes every session for that document with no confirmation. `clearChatHistory(sessionId)` is actually passed the content id.
    - The upload progress bar is simulated: it shows "Generating embeddings…" after 1.5 s regardless of what's happening, then "processed successfully" when the job has only been queued.

## 2. Security

### Critical
- **No authentication anywhere, and the backend uses the Supabase service-role key**, which bypasses row-level security (RLS). Anyone who can reach the API can list every document with its full text, read every chat, delete anything, and spend the Gemini quota.
  - CORS doesn't protect this: the browser talks to Next.js, which calls FastAPI server-to-server, and tools like curl ignore CORS anyway.
- **Nothing is rate-limited.** A failed generation can cost up to 9 Gemini calls per click. The client makes 3 attempts on any 5xx, even for POSTs that shouldn't be repeated; each backend attempt then retries 3 times, including errors that will never succeed (the logs show `404 models/gemini-3-flash is not found` retried).

### High
- **`next@15.5.12` has 26 npm advisories, including two critical remote-code-execution bugs** (GHSA-p293-qw3h-jr36, GHSA-2xp9-vwfh-vxw4). 15.5.26 fixes them without a major version bump. In total npm audit reports 26 vulnerable packages (1 critical, 18 high).
  - The axios, form-data and follow-redirects findings come only from the unused `youtube-transcript-api` npm package.
- **Backend pins:**
  - `fastapi==0.110.0` forces starlette 0.36.x, which has multipart denial-of-service CVEs (CVE-2024-47874, CVE-2025-54121). The app accepts multipart uploads.
  - `nltk==3.8.1` is never imported but carries CVE-2024-39705.
  - The `python-multipart>=0.0.12` floor allows CVE-2024-53981.
- **Debug endpoints are live:**
  - `GET /test_chat_insert` inserts a junk chat row on every request, including from crawlers.
  - `GET /test-process` spends embedding quota.
  - `GET /test-youtube` reveals server file paths.
  - Flashcard 500 errors return the full server traceback.

### Medium
- **`YOUTUBE_COOKIES` is a personal Google session stored on a server** — a credential-leak risk and a ban risk for the Google account.
  - Locally it doesn't even load: the code reads `os.environ`, which pydantic-settings doesn't fill, and python-dotenv can't parse `.env` lines 22–28.
- **The only schema in the repo creates every table without RLS**, and `tools/diagnose_network.py` hardcodes the Supabase project host. With RLS off, the anon key (which is meant to be public) gives full read/write access. The live database wasn't inspected; check this.

### Low
- **Prompt injection:** untrusted document text and chat history go into the system prompt. Raw HTML is blocked, but markdown images still render, so a malicious document can make the model emit tracking-pixel URLs.
- **Quiz answers reach the browser early:** `GET /quiz/{id}` sends all correct answers before the user answers, so server-side grading achieves nothing.
- On the plus side: no `.env` was ever committed (git history checked), and every database call is parameterized.

## 3. Architecture

- **Every request makes three hops** (browser → 13 hand-written Next.js route files → FastAPI → Supabase/Gemini). The middle layer adds no auth, validation or caching.
  - It does add latency, a second cold start, the 4.5 MB cap, and 236 lines that a `rewrites()` entry would replace.
  - Every page is `"use client"`, so it's a single-page app with a proxy bolted on.
- **There are two complete YouTube pipelines in two languages.** `lib/youtube-transcript.ts` says in its header that it "replicates the exact approach used by the Python youtube-transcript-api". `youtube_service.py` uses that same library plus a hand-rolled cookie parser.
  - Both run from cloud IPs, which YouTube blocks. Reports from 2026 say caption endpoints now return 200 with an empty body unless a proof-of-origin (PO) token is sent.
  - The code already has a branch for exactly that ("Caption content was empty"). Not tested live.
- **No durable job system:** no queue, retries, resume, or real progress.
- **Frontend and backend types are hand-written and drifting.** `Flashcard.content_id` is stripped by FastAPI's `response_model`, and chat `sources` are typed `string[]` but arrive as objects.
- **Retrieval degrades as data grows** (based on the schema in the docs):
  - The `ivfflat` index is built on an empty table, which pgvector advises against.
  - Results are filtered by `content_id` only after the approximate search, so once the table is big enough for the index to kick in, per-document recall quietly drops.
  - There's no index on `chunks.content_id`.
- **AI output is trusted blindly:** no `response_schema`, no check that `correct_answer` is one of the options, and a missing key means a 500.
- **Logging isn't configured**, so every `logger.info` is dropped. Errors go to three ad-hoc files; `router_error.log` is opened with `"w"`, so it only ever holds the last crash.
- **Useful metadata is thrown away.** YouTube segment timestamps are dropped during the `" ".join(...)` of the transcript, and `source_page` is stored but never shown. That rules out the best citation feature available: "jump to 12:34".

## 4. Dead, redundant and repetitive code

### Dead or unreachable

| What | Where |
|---|---|
| Whole `study_progress.py` router (shadowed by `content.py`) | `routers/` |
| `/test-youtube`, `/test-process`, `/test_chat_insert` | `content.py`, `chat.py` |
| A second, naive `chunk_text`; `generate_embedding`; unused imports | `embedding_service.py` |
| `summarize_for_context` (only truncates, and is never called) | `ai_service.py` |
| `settings.youtube_cookies`; `getattr(request, 'count', …)` (no such field, so always the default) | `config.py`, both generate routers |
| 404 branches after `.single()`, which raises first | 3 routers |
| YouTube regex patterns 2 and 3 (pattern 1 already matches everything they do) | Python and TS |
| `[DONE]` check (the backend never sends it), `getName`, unused `NextRequest` | `api.ts`, `youtube-transcript.ts`, `contents/route.ts` |
| `ErrorResponse`, `ChatHistoryResponse`, `ChatMessageResponse`, `ApiResponse`, `StudyProgress` | `schemas.py`, `types/index.ts` |
| `carousel.tsx` (214 lines) and `embla-carousel-react` | never imported |
| `youtube-caption-extractor`; `youtube-transcript-api` plus its 38-line hand-written `.d.ts`; `@radix-ui/react-label` (already included in `radix-ui`) | `package.json` |
| `nltk` (the README claims NLTK chunking; it's actually a regex) | `requirements.txt` |
| `.gradient-glow`, `.interactive-card`; the `next/font` copy that the `body` rule overrides | `globals.css` |
| 5 leftover create-next-app SVGs; a 780 KB favicon stored twice; 2.8 MB of `docs/Images` the README doesn't use | `public/`, `app/`, `docs/` |
| 7 of the 8 `test_*.py` files are scripts, not tests (hardcoded ids, calls to localhost). `test_models.py` calls Gemini at import time through the retired SDK. Only `test_content.py` has real tests (3, passing). | `backend/tests/` |
| `debug_transcript.py` can't import `app` (its `sys.path` fix points at `tools/`) | `backend/tools/` |

### Duplicated
- **Ingestion logic, several times over:**
  - YouTube transcript extraction exists twice.
  - Video-ID parsing exists four times; the home-page version is looser and accepts URLs the backend rejects.
  - There are two process-video endpoints and three copy-pasted background pipelines.
- **Two translation paths with different "is it English?" checks.** One is `!= "en" and != "en-US" and != "en-GB" and "en" not in code`, where the last clause makes the first three pointless.
- **Other logic written more than once:**
  - The study-progress upsert is written 3 times.
  - Grading happens 3 times: per answer, in `evaluateLocally`, and on the server.
  - The flashcard and quiz routers are about 90% identical, with opposite error handling.
- **Magic numbers:**
  - `15000` appears twice.
  - `[:768]` appears three times. It only works because gemini-embedding-001 supports truncation; request `output_dimensionality=768` instead of downloading 3,072 numbers and discarding three quarters.
  - 20 MB is hardcoded in three places.
  - The `BACKEND_URL` fallback is pasted 16 times across 13 route files, 12 of which are the same boilerplate.
- **Frontend copy-paste:**
  - Separate YouTube and PDF handlers on the home page.
  - Three hand-copied activity cards and three progress rings on the dashboard.
  - The same badge color logic in two places.
  - Duplicated headers and empty states on the flashcard and quiz pages.
  - `ThemeToggle` rendered twice.
- **Docs:**
  - 177 KB of planning markdown, including both `Implementation Plan.md` and `implementation_plan2.md`, plus three contradictory schemas.
  - 10 of the 12 rows in the README's API table point to paths that don't exist.
  - The README promises an AI summary/notes feature that has no code behind it.

## 5. Performance

- **The event loop is blocked everywhere.**
  - Every route is `async def`, but the Gemini (google-genai) and Supabase calls inside them are synchronous. With one uvicorn worker, one user's 20-second generation freezes everyone, including the status polls.
  - Streaming loops over a synchronous stream, and translating a long transcript makes one blocking call per chunk in sequence.
  - Only the YouTube fetch does this correctly (`asyncio.to_thread`). Both SDKs have async clients (`client.aio`, `acreate_client`).
- **Responses are bloated.** `GET /contents` is `select("*")`, so it returns every document's full text.
  - The home page downloads the whole library to show 3 titles.
  - The library page re-downloads it every 5 s while anything is processing.
  - The status poll re-fetches the full transcript every 3 s.
- **The dashboard makes 4 sequential requests** that download full decks, quizzes (answers included) and every chat session, only to count them. It repeats this every 3 s while processing, because each poll returns a new `content` object.
- **Streaming chat re-renders and re-parses the markdown of every message on every chunk**, and triggers a smooth scroll each time.
- **Assets:**
  - The font is downloaded twice: a render-blocking Google Fonts `@import` plus `next/font`, in six weights.
  - The favicon is 780 KB, where ~10 KB is normal.
  - Thumbnails use full-resolution `maxresdefault.jpg` with image optimization turned off.

## 6. Readability and quality

- **Error handling:** ruff flags 34 blind `except Exception` and 13 re-raises without `from`. FastAPI's plain-text 500 bodies make the proxies' `response.json()` throw, so the real error is replaced with a generic message at two layers.
- **Comments that don't match the code:**
  - "Strip any tracking parameters" (nothing is stripped).
  - "Using standard img" above a `next/image`.
  - "Add the backend directory to path" (it adds `tools/`).
  - A "summarize" docstring on a function that only truncates.
- **Code smells:**
  - Imports inside functions, apparently to dodge circular imports.
  - `import builtins; builtins.open(...)`.
  - Four `eslint-disable react-hooks/exhaustive-deps` comments. Treat each as a bug marker; one of them hides the quiz bug.
- **Structure and hygiene:**
  - Client pages run to ~400 lines, mixing data fetching, state and markup.
  - No data-fetching library, so polling, retries and loading states are hand-rolled on every page.
  - Indentation mixes 2 and 4 spaces, with no formatter and no CI.
- **Accessibility:**
  - PDF upload is impossible with a keyboard: the file input is `display:none` behind a click-only div.
  - Clickable cards are divs that can't be focused.
  - The delete button has no label and only appears on hover.
  - Global Space/Enter handlers override native button behavior.
- **What's good:** `tsc --strict` passes with 0 errors, ESLint reports 0 errors and 2 warnings, `next build` succeeds, the routers/services/prompts split is sensible, and the UI is genuinely polished.

## 7. Is it outdated?

| What's used | Status (Sept 2026) |
|---|---|
| `gemini-2.0-flash` (default in code) | Shut down June 1, 2026 |
| `text-embedding-004` (default in code, README) | Shut down Jan 14, 2026 — six weeks before the first file. Presumably why the `[:768]` slice on gemini-embedding-001 exists. |
| `gemini-2.5-flash` (local `.env`) | Limited to existing users; new projects are pointed to `gemini-3.8-flash` / `gemini-3.5-flash-lite` |
| `gemini-embedding-001` (local `.env`) | Fine until May 14, 2028. Successor is `gemini-embedding-2`; switching means re-embedding everything. |
| google-genai 1.3.0 | 2.25.0 is current (107 releases newer). `generateContent` is still supported; Google recommends the Interactions API for new code. |
| google-generativeai | End of life since Nov 30, 2025 |
| youtube-transcript-api 1.2.4 | Still the latest release, but blocked from cloud IPs |
| next 15.5.12 | 15.5.26 patches the critical bugs; 16.3.7 is current |

The stack itself isn't outdated; the pins are, and both model IDs hard-coded as defaults are dead. For AI apps, keep model IDs in config and check them at startup instead of baking them into code.

## 8. Worth continuing, and where to take it

As a portfolio project, yes. What's missing (auth, durable jobs, retrieval quality, review scheduling, tests) is exactly the engineering that makes a project stand out. As a product, the generic version is already a Google feature: NotebookLM has flashcards, quizzes, audio overviews and mind maps. Keep the UI, rework the backend, and pick an angle NotebookLM doesn't own.

### Possible angles
- **Retention:** anyone can generate cards; getting people to come back tomorrow is the hard part. Spaced-repetition scheduling with FSRS (`ts-fsrs` on npm, `fsrs` on PyPI) across all sources, a daily review queue, and streaks.
- **Coding tutorials:** the demo content is a JavaScript tutorial. Gemini's video understanding can pull the code shown on screen and turn it into runnable exercises and "fix the bug" cards.
- **Regional-language learners:** Hindi transcripts are already handled. Add bilingual cards and explanations in the learner's own language.

### Upgrades to what exists
- **Flashcards:** Again/Hard/Good/Easy grading, editable and fill-in-the-blank cards, Anki export.
- **Quiz:**
  - Cover the whole document instead of the first 15,000 characters.
  - Short answers graded against a rubric.
  - Explain why each wrong option is wrong, with citations.
  - Re-quiz missed concepts; reveal answers only after submission.
- **Chat:**
  - Citations that jump to a timestamp in an embedded player or open the right PDF page.
  - Rewrite follow-up questions using the chat history before searching.
  - Combine vector search with Postgres full-text search, then rerank.
  - A real full-document path for "summarize", and a Socratic mode.
- **Ingestion:**
  - Use Gemini's native YouTube URL input instead of either scraper. It's in preview and free, works only on public videos, allows 8 hours a day on the free tier, and also sees slides and on-screen code.
  - Handle PDFs through Gemini's document understanding, which also fixes scanned PDFs.
  - Upload files directly to Supabase Storage to get past the 4.5 MB cap.

### New features
- **Teach-back mode:** the learner explains a concept; the AI grades the explanation against the source and names the gaps.
- **Pause-and-quiz video player:** the video stops at each chapter and asks two questions before continuing.
- **Voice review:** hands-free review sessions over Gemini's Live API.
- **Exam planner:** enter an exam date and get a daily review plan plus mock exams weighted toward weak spots.
- **Misconception tracker:** "you keep confusing X with Y", followed by contrast cards that target the confusion.
- **Class mode:** a teacher uploads a lecture and sees where the whole class is struggling.

## 9. Suggested order

1. **Stop the bleeding:** upgrade Next to 15.5.26 or later, delete the debug endpoints, stop returning tracebacks, add Supabase Auth with RLS and rate limits, and take the Google cookies off the server.
2. **Make a fresh clone work:** model IDs in config with a startup check, a real lockfile, and migrations committed to the repo.
3. **Delete everything in section 4,** collapse the proxy routes, and keep a single YouTube path (Gemini's native one).
4. **Fix the section 1 bugs,** writing a test for each.
5. **Architecture:** async clients, a jobs table with a worker, Pydantic output schemas, logging config, and CI. Decide whether FastAPI stays; if ingestion moves to Gemini, most of the reasons to use Python go away.
6. **Then build features.**

---

## How this was verified

- Read every source file in `backend/` and `frontend/src/`.
- Ran `tsc --noEmit`, ESLint, `next build` and `npm audit` on a temporary copy of the frontend.
- Ran ruff, vulture and the one real test file (`tests/test_content.py`: 3 passed).
- Listed the registered FastAPI routes to confirm the duplicate and debug endpoints.
- Checked pinned Python versions against the OSV vulnerability database and PyPI (including wheel availability on Python 3.13).
- Searched git history for committed secrets (none found).
- Read Gemini's deprecation and video-understanding docs (last updated 2026-09-23/24).

**Not verified:** the live Supabase schema and RLS settings, how the deployed Render/Vercel services behave, and live YouTube scraping.
