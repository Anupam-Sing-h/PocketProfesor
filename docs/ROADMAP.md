# PocketProfesor — Revamp Roadmap

Based on [AUDIT.md](AUDIT.md) (2026-09-29). Effort is in focused working days; double it for evenings and weekends.

## Rules for the whole revamp

- **Branch first.** The pre-revamp state is tagged `v0-legacy`. Work happens on branches, one per phase or step.
- **One PR per step.** Don't mix a refactor and a behavior change in one PR, so a regression always points to a single change.
- **Test before fixing.** For every bug in audit §1, write a failing test, then fix it.
- **Don't fix code you're about to replace.** The progress counter, the polling and the three ingestion pipelines all get replaced in Phases 5–7. Before then, only fix what's exposed to attackers or corrupts data.
- **Don't:** rewrite from scratch; add LangChain or LlamaIndex (the pipeline is five functions); upgrade Next.js to v16 in the middle of the rebuild; build "class mode" before auth exists.

## Phase 0: Decisions and damage control (1–2 hours)

1. **Limit exposure.** The live backend has no auth. Until Phase 1 is deployed, pause the Render service, or keep only demo content in the database. If the Google billing setup allows it, put a spend cap or low quota on the Gemini key.
2. **Kill the cookie session.** Delete `YOUTUBE_COOKIES` from Render's env vars, then sign that browser session out in the Google Account (Security → Your devices) so the stored cookies stop working.
3. **Pick the product angle.** Recommended: spaced repetition as the core loop. Other angles (coding tutorials, bilingual cards) plug into it later.
4. **Decide the backend.** Recommended: keep FastAPI, with the browser calling it directly (no Next.js proxy). Go all-TypeScript only if one deployment matters more than Python's PDF/eval tooling. Write both decisions down; they drive Phases 4–6.

## Phase 1: Security hotfix (1 day, deploy immediately)

1. **Patch Next.js** to 15.5.26 (exact pin), with a matching `eslint-config-next`.
2. **Remove unused npm packages:** `youtube-caption-extractor`, `youtube-transcript-api` and its `.d.ts`, `embla-carousel-react` and `carousel.tsx`, `@radix-ui/react-label` (`label.tsx` imports from `radix-ui`).
3. **Close the debug holes.** Delete `/test-youtube`, `/test-process`, `/test_chat_insert`. Replace the traceback in the flashcard 500 response with a generic message plus `logger.exception(...)`.
4. **Fix backend dependencies.** Remove `nltk`; upgrade `fastapi` (patched starlette) and `python-multipart`; run `pip-audit` until clean.
5. **Remove the duplicate study-progress routes from `content.py`.**
6. **Stop the retry storm.** Client: `fetchWithRetry` retries only GET. `ai_service`: retry only on 429/5xx with backoff, never on 4xx.

Done when: `npm audit --omit=dev` shows no critical or high issues, `pip-audit` is clean, `/test-*` return 404, and the dashboard shows no 500s.

## Phase 2: Make it reproducible (2–3 days)

1. **Python tooling.** `uv` with `pyproject.toml`, `.python-version` (3.13) and `uv.lock`; drop `requirements.txt`. Dev deps: pytest, pytest-asyncio, ruff, pip-audit.
2. **Database as code.** `npx supabase init`, `supabase link`, `supabase db pull` to capture the live schema as migration #1. Delete the SQL from `docs/`. Use `supabase start` for a local database.
3. **Configuration.** Model IDs only from settings (`gemini-3.8-flash` or `gemini-3.5-flash-lite`, plus the embedding model). At startup, call `client.models.get()` for each and fail fast. Upgrade google-genai to 2.x here and re-test every flow.
4. **Logging.** `logging.config.dictConfig` once in `main.py`; delete the ad-hoc log files and `backend/logs/`.
5. **Formatting and hooks.** `ruff format` and one frontend formatter, via pre-commit.
6. **CI (GitHub Actions).** Backend: `uv sync --frozen`, ruff, pytest, pip-audit. Frontend: `npm ci`, lint, `tsc --noEmit`, `next build`, `npm audit --omit=dev --audit-level=high`. Dependabot or Renovate weekly.
7. **README.** Rewrite Getting Started; replace the API table with a link to FastAPI's `/docs`.

Done when: a fresh clone runs locally in 15 minutes using only the README, and CI is green.

## Phase 3: Delete and dedupe, no behavior change (2 days)

1. **Pure deletions:** everything in audit §4's dead-code table (dead functions/schemas/types, unused CSS, create-next-app SVGs, duplicate 780 KB favicon, `implementation_plan2.md`, the 7 script-style tests, broken `tools/` scripts).
2. **One of each.** One video-ID parser per language; size limits and magic numbers in a constants module.
3. **One pipeline.** Merge the three background tasks into one `ingest(content_id, source)`; merge flashcard/quiz generation into one helper.
4. **Remove the proxy layer.** `api.ts` calls FastAPI via `NEXT_PUBLIC_API_URL`; delete 12 of 13 route files (keep `process-video` until Phase 6).
5. **Frontend components.** Extract `ActivityCard`, `StatCard`, `StatusBadge`, `PageHeader`, `EmptyState`.

Done when: ESLint and vulture report nothing unused, and every flow behaves exactly as before.

## Phase 4: Auth and data ownership (3–4 days)

1. **Sign-in.** Supabase Auth via `@supabase/ssr` (magic link plus Google).
2. **Ownership column.** Migration adding `user_id uuid not null references auth.users` to every table; backfill existing rows to the owner's account.
3. **RLS on every table:** `user_id = (select auth.uid())`. Storage bucket policies too.
4. **Authenticate FastAPI.** A `get_current_user` dependency verifies the Supabase JWT (JWKS); per-request Supabase client with the user's token so RLS enforces ownership. Service-role key only in the worker (Phase 5).
5. **Rate limits and daily quotas** per user on ingest, generate and chat.
6. **Quiz answers.** Stop sending `correct_answer` before submission; grade per answer on the server.
7. **Prompt-injection basics.** Retrieved text goes in the user turn, fenced and marked as data; disable image rendering in ReactMarkdown.

Test: two users; an automated test against local Supabase asserts user B gets zero rows or 404 for all of A's content.

Done when: unauthenticated calls return 401, the cross-user test passes, and the web process has no service-role key.

## Phase 5: Backend core rebuild (~1 week)

1. **Async everywhere:** `client.aio` for Gemini and the async Supabase client.
2. **An LLM layer (`app/llm.py`)**: `generate_json(schema)` (Pydantic `response_schema`), `stream_text()`, `embed(texts, task)` with `output_dimensionality=768`. Timeouts, retries only on 429/5xx with backoff and jitter, token-usage logging, and a fake for tests.
3. **Validate every AI output** (4 unique options, `correct_answer` among them, valid difficulty). On failure, retry once with the error, then fail the job cleanly.
4. **Durable jobs.** `jobs` table (status, step, progress, attempts, error, lock timestamp); worker process claims with `SELECT … FOR UPDATE SKIP LOCKED`, retries with backoff, re-queues stale locks. API only enqueues. Needs an always-on host (compare current pricing).
5. **Real progress** via Supabase Realtime on the job row (or a small `/jobs/{id}` poll).
6. **Whole-document generation.** Count tokens; under a budget (~200k), send the full text; above it, map-reduce over sections.
7. **Retrieval.** Drop `ivfflat`; exact search filtered by a btree index on `content_id`. Store embedding model name and dimension per chunk.
8. **Chat reliability.** Newest-first history then reverse; SSE `error` event on failure; save assistant message only when complete (or mark partial).

Done when: five concurrent generations don't slow `/health`; killing the worker mid-job leads to the job resuming; no unvalidated AI output reaches the database.

## Phase 6: Ingestion v2 (3–4 days)

1. **YouTube via Gemini's native URL input** (preview; public videos only; 8 h/day free tier). Ask for JSON transcript segments with start seconds plus chapters; title from oEmbed. Spot-check against real captions, cap length (e.g. 90 min), keep a "paste transcript" fallback. Delete both scrapers and all cookie code.
2. **PDF.** Browser uploads straight to Supabase Storage (`{user_id}/{content_id}.pdf`, signed upload URL); API receives only the path. Worker extracts with PyMuPDF; pages without a text layer go to Gemini document understanding.
3. **Keep the metadata:** `start_s`/`end_s` or `page` on every chunk.
4. **Re-embed everything** with the chosen embedding model as a one-off job (cheapest time to move to `gemini-embedding-2`; check the normalization guidance for reduced dimensions).

Done when these work from the deployed worker: five test videos (one in Hindi), a scanned PDF, a 30 MB PDF.

## Phase 7: Frontend repair (3–4 days)

1. **Data fetching** with TanStack Query; fetch only the fields each view needs.
2. **Quiz** as a `useReducer` state machine (fixes the lost last answer); Vitest unit tests.
3. **Flashcards.** Clamp the next index inside the state setter; reset swipe tracking on touchstart and ignore taps; `error.tsx` per route segment.
4. **Chat.** `memo` bubbles, throttle auto-scroll; `@plugin "@tailwindcss/typography";` and `remark-gfm`; numbered source chips; confirm before clearing; textarea with Shift+Enter.
5. **Layout and assets.** `relative` on the thumbnail wrapper; font via `next/font` only; image optimization with `remotePatterns`, `hqdefault` thumbnails.
6. **Accessibility.** Real buttons/links, keyboard-operable upload, labels on icon buttons, shortcuts scoped to their component; check with axe or Lighthouse.
7. **Honest UX.** Progress and errors from the jobs table, with a Retry button.
8. **Upgrade to Next.js 16** as its own PR, using the upgrade codemod.

Done when a Playwright happy path (upload PDF → flashcards → quiz → chat) passes in CI, and main pages score ≥95 on Lighthouse accessibility.

## Phase 8: Quality gates (start alongside Phase 5, then ongoing)

- **Tests:** pytest units (chunker, validators, LLM layer with the fake); integration tests against local Supabase for RLS and jobs; one Playwright end-to-end test.
- **RAG evaluation:** `backend/evals/` with 3 documents × 15 questions tagged with the answering chunk/timestamp; measure top-5 hit rate; rerun on every prompt, chunking or model change.
- **Cost tracking:** tokens per job and per user.
- **Error tracking (optional):** Sentry free tier.

## Phase 9: Features, in this order

1. **Spaced repetition with FSRS.** Per-user card-state table plus review log; schedule on the server with the `fsrs` PyPI package; Again/Hard/Good/Easy and a "Due today" queue on Home. Replaces `flashcards_reviewed`. Regenerating a deck adds or soft-deletes cards, never wipes review history.
2. **Citations that jump.** Embedded YouTube player seeking to the cited timestamp; pdf.js viewer on the cited page.
3. **Better quizzes.** Whole-document coverage, explanation per wrong option, rubric-graded short answers; missed concepts become FSRS cards.
4. **Better chat.** History-aware query rewriting; hybrid search (Postgres full-text + vector, reciprocal rank fusion); ingestion-time summary for "summarize" questions.
5. **The angle feature:** code extraction from tutorials, or teach-back mode.

Track return rate: a simple `events` table; watch day-1 and day-7 returns.

## Timeline at a glance

| Phase | Focused days | Outcome |
|---|---|---|
| 0 Decisions | <1 | Exposure limited, direction set |
| 1 Hotfix | 1 | No known critical vulnerabilities, no debug endpoints |
| 2 Reproducible | 2–3 | Clone → running in 15 minutes, CI green |
| 3 Cleanup | 2 | ~800 fewer lines, same behavior |
| 4 Auth | 3–4 | Per-user data enforced by RLS |
| 5 Core rebuild | ~5 | Async, durable jobs, validated AI output |
| 6 Ingestion v2 | 3–4 | YouTube works from cloud IPs, any PDF size |
| 7 Frontend | 3–4 | Audit §1 bugs gone, accessible, end-to-end tested |
| 8 Quality | ongoing | RAG evaluation and tests guard every change |
| 9 Features | open-ended | Spaced repetition first |

Phases 0–7: roughly 4–5 focused weeks.
