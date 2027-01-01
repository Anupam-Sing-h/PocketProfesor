# PocketProfessor roadmap

Goal: Make it safe to study private material, preserve previous work when generation fails and measure what a learner remembers. Start with the [16 December 2026 audit](AUDIT.md) of `5c0061d`. **Phase 1 is reopened.** Phase 0 status is recorded below. Later tasks remain proposed. The September fixes that passed remain regression requirements.

## Delivery order

| Phase | Outcome | Audit findings | Focused days |
|---|---|---|---:|
| [0](#slice-1-phase-0-establish-a-recoverable-baseline) | Recreate and recover the baseline | A1, A3, A12 | 1–2 |
| [1A](#slice-2-phase-1a-reopen-the-security-release) | Restore dependency and release checks | A1, A2, A7, A12 | 2–3 |
| [1B](#slice-3-phase-1b-protect-material-and-correct-study-results) | Protect saved work and repair grading and navigation | A4–A8 | 3–5 |
| [2](#slice-4-phase-2-isolate-accounts-and-limit-spending) | Isolate accounts and enforce budgets | A1, A3, A5, A6 | 5–8 |
| [3](#slice-5-phase-3-make-ingestion-recoverable) | Recover interrupted processing | A7, A9, A10, A11 | 5–8 |
| [4](#slice-6-phase-4-verify-coverage-and-source-quality) | Measure coverage and verify sources | A8, A9 | 5–8 |
| [5](#slice-7-phase-5-simplify-the-application-and-qualify-a-pilot) | Simplify the UI and qualify a pilot | A6, A7, A10–A12 | 4–7 |
| [6](#slice-8-phase-6-test-a-daily-review-loop) | Test a daily recall workflow | A4–A6, A9 | 5–10 |
| [7](#slice-9-phase-7-choose-one-expansion) | Evaluate one product extension | Pilot evidence | Estimate after Phase 6 |

Allow **30–51 focused days through Phase 6** for one developer. This is a planning range. Re-estimate after the schema review and worker trial. It excludes waiting for provider access, migration windows and pilot observation.

**Approved release policy.** Keep development private with synthetic data through Phase 2. Use isolated staging for Phases 3–5. Require the [release gates](PHASE-0.md#10-progressive-release-approved) before private cloud use. After Phase 5 consider a separately approved invitation pilot, then controlled public beta and wider availability. No phase automatically authorizes exposure.

**How to use this plan.** Each slice covers one phase. Split the numbered tasks into reviewable changes. Record a failing regression before repairing a bug, rerun it on the same fixture afterwards, and retain dated results against the candidate revision. Require independent review before merging. Keep credentials and user material out of evidence. Proposed paths and commands below describe future deliverables.

Proof levels indicate the minimum evidence. L1 covers automated checks. L2 exercises the real interface. L3 also reads the result back through a separate path. L4 demonstrates the same scenario failing on the baseline and passing after the repair. For new functionality use L3. Use L4 for each regression even when the wider phase calls for L3.

## Slice 1. Phase 0. Establish a recoverable baseline

**17 December 2026 · Phase 0 complete. GO for local Phase 1A engineering only.** [Recovery evidence and decisions](PHASE-0.md). All three baseline checks passed. All ten decisions are approved. Supabase and Render were confirmed inactive or suspended. Vercel production pauses were confirmed in the dashboards. Keep services paused. Preview isolation, Google session revocation, hosted recovery, provider limits and the complete managed stack remain unverified. Start fresh without legacy data. No deployment, spending or publication is authorized.

- Depends on: none
- Files: `docs/PHASE-0.md`, `docs/ROADMAP.md`, ignore rules and `supabase/`. Application code and README were inspected only.
- Change: establish what is running and how to reproduce it before changing data.
- User sees: production stays offline during local engineering.

### Tasks

1. Inventory the frontend, API, database and storage environments. Record deployed commits, runtime versions, public entry points, backup schedule and configuration **names**. Verify the local `v0-legacy` reference and the audited hotfix revision separately from deployment status.
2. If a public installation has no ownership checks, restrict it to approved operators or suspend access. Check the provider budget. Retire any personal YouTube session used by the server and revoke that session at its source. Keep a transcript paste option in the design.
3. Capture a schema-only baseline from an authorized database. Review table and ID types, constraints, cascades, grants, RLS policies, storage rules, extensions, vector dimensions, indexes and `match_chunks`. Compare with historical SQL and both API type definitions. Exclude data, secrets and environment-specific roles from version control.
4. Recreate the schema locally. Seed synthetic content, cards, questions, chunks, progress and messages. Record how to back up and restore in an isolated target. Keep the legacy project isolated. Start the new service empty.
5. Document clean setup prerequisites, failing checks and external blockers. The owner [approved a private first release](PHASE-0.md#1-audience-approved-on-17-december-2026) with room for future multi-user access. The [approved study workflow](PHASE-0.md#2-initial-release-scope-approved-on-17-december-2026) includes AI-generated study schedules, mind maps and knowledge graphs. The [input plan](PHASE-0.md#3-supported-learning-materials-approved-on-17-december-2026) includes limited YouTube playlist and GitHub repository imports. The [cloud AI decision](PHASE-0.md#4-cloud-ai-direction-revised-on-17-december-2026) retains both tutor modes and nine quality standards. Use one hosted API, managed Supabase and a browser frontend. No local model or local worker is required. Apply [cost controls](PHASE-0.md#8-controlled-spending-approved) and the [fresh start](PHASE-0.md#9-fresh-start-approved). All later pilot work is conditional on separate approval.

### Acceptance criteria

- [x] Each environment has a recorded revision or an explicit unknown with a named verification step. Unverified public access remains restricted.
- [x] Migrations recreate an empty local database. Seeded IDs round-trip through the API, or a documented adapter reconciles the types before dependent work begins.
- [x] A restore rehearsal preserves row counts, sample relationships and a known vector search result. No customer data is copied into the repository.

### Verification and rollback

- Proof: L3. Run `backend/venv/Scripts/python.exe -B supabase/rehearsal/run.py`. The isolated CLI reset and restore preserved nine synthetic rows, five cascading relationships, search results and eight catalog fingerprints. FastAPI returned IDs 41 and 42 through PostgREST. SQL confirmed the progress counter stayed at 1 on the source and reached 2 on the restored database.
- Rollback: discard disposable targets and revert the proposed migration files. Keep restrictions in place until access is verified. Never reset a linked deployment.

## Slice 2. Phase 1A. Reopen the security release

Phase 0 supports local dependency work. Keep hosted access on hold until the new environment passes recovery and release checks.

- Depends on: slice 1
- Files: `frontend/package*.json`, `backend/requirements.txt`, proposed `backend/pyproject.toml` and `backend/uv.lock`, `backend/tests/`, `backend/app/main.py`, `backend/app/routers/`, `.github/workflows/` and `README.md`.
- Change: make clean installs, security checks and failure reporting repeatable.
- User sees: actionable failures without stack traces and a setup guide that matches the application.

### Tasks

1. Patch the supported Next.js line with its matching lint preset. Resolve `source-map-js` and `semver` findings and review the PostCSS override. Use the current registry result to pick versions. Evaluate any major upgrade separately.
2. Pin the Python runtime and lock transitive dependencies. Separate runtime, tests and diagnostic tools. Use one dependency source and generate a requirements export only if the host requires it. Compare a clean runtime with the eight local advisory matches in A2.
3. Move the legacy `test_api`, `test_fetch`, `test_generate`, `test_models`, `test_process`, `test_regex` and `test_yt` scripts out of default discovery. Retain useful cases as assertions with fixtures. Remove import-time network calls and keep live provider smoke tests opt-in.
4. Add CI for frozen installs, Python lint, pytest, dependency scans, frontend lint, type checking, component tests and a production build. Schedule dependency checks. Preserve the 28 existing cases, including debug routes, retry limits and fractional progress.
5. Centralize sanitized errors and logging. Remove raw database text from ingestion responses. Set server-side byte, transcript, chat and concurrency limits. Reject oversize input before expensive work. Keep liveness separate from readiness for missing configuration or an unavailable database.
6. Correct the README setup, models, API discovery, upload limits and feature list. Verify both configured model IDs with a small authorized staging request before release. Keep unit tests independent of credentials.

### Acceptance criteria

- [ ] Clean installs use the committed locks without changes. The runtime Python audit is clean and the production npm tree has zero high or critical findings. Record dispositions and review dates for lower-severity and tooling findings.
- [ ] Default tests pass offline with no real credentials. CI runs on a clean checkout, including the frontend production build. A second developer can start the seeded app using the README.
- [ ] Removed routes return 404, routes remain unique and a transient failure never causes a second client POST or DELETE. Permanent provider errors stop on the first call. A transient generation failure stops within three attempts.
- [ ] With the database disabled, readiness returns 503 and liveness stays 200. Restoring it recovers readiness. Oversize requests produce 413 before provider use. Forced failures disclose no internal exception text.
- [ ] A seeded dashboard loads without unexpected 5xx responses. Record staging model and deployment checks separately from local CI.

### Verification and rollback

- Proof: L4 for regressions. Compare the [audit commands](AUDIT.md#verification-record) on baseline and candidate. On the candidate run `uv sync --frozen`, `uv run pytest` and `pip-audit` against the exported runtime lock. In `frontend/` run `npm ci`, `npm run lint`, `npx tsc --noEmit`, the new test script, `npm run build` and `npm audit --omit=dev --audit-level=high`. Check readiness twice during a staged outage and recovery.
- Rollback: restore the previous compatible lock pair and build in staging. Keep access restricted if that version has open advisories. Never revert to public exposure to restore availability.

## Slice 3. Phase 1B. Protect material and correct study results

Use the captured schema and the test harness to add safe replacement. Ownership follows in Phase 2.

- Depends on: slice 1, 2
- Files: `backend/app/routers/{flashcards,quiz,study_progress}.py`, `backend/app/models/schemas.py`, `backend/app/services/{rag_service,vector_store}.py`, `frontend/src/app/study/[id]/`, `frontend/src/hooks/`, migrations and test fixtures.
- Change: make generation atomic, grading authoritative and state transitions predictable.
- User sees: a failed regeneration leaves the previous set usable. The final answer counts, taps flip cards and incomplete chat replies are labeled.

### Tasks

1. Add malformed-output, failed-write and concurrent-regeneration tests against a disposable database. Require nonempty fields, allowed difficulties, distinct questions, four unique options and one answer among them. Validate the entire set before writing.
2. Save immutable set versions with stable item IDs. Insert and activate a complete version in one transaction. Reject stale concurrent updates or serialize them. Deduplicate retries with a request ID. Keep old versions reachable by existing attempts.
3. Fix the stale quiz callback. Bind submissions to one quiz version. Send no answer key or explanation before grading. Return stored question IDs, one rounding rule and a persisted result. Replace local fallback grading with retry that preserves selected answers.
4. Bound navigation inside the state update, cancel pending transitions on deck change and reset touch coordinates on every gesture. Separate taps, horizontal swipes and vertical scroll. Scope shortcuts to active controls. Remove fabricated completion percentages. Keep synthetic legacy totals separate from recall data.
5. Distinguish retrieval failure, zero matches, generation interruption and persistence failure. Load the newest ten messages in chronological order. Require an explicit terminal event for success. Handle an incomplete stream and let the learner retry without duplicate messages.
6. Replace timer-based upload claims and hardcoded quota diagnoses with truthful pending, unavailable and failed states. Stop overlapping polls and distinguish a temporary network outage from a failed processing job.

### Acceptance criteria

- [ ] With old material present, an empty item, invalid answer, failed insert or second simultaneous activation never produces a missing or mixed set. A retry of one request creates one active version. Historical attempts still resolve.
- [ ] In one-question and eight-question fixtures, a correct final choice earns 1/1 and 8/8. Question 42 returns ID 42. A failed submission keeps the selections. A retry creates one saved result visible after reload.
- [ ] Repeated input never leaves the bounds of a two-card deck. A stationary tap advances zero cards, a valid swipe advances one, and changing decks clears stale transitions.
- [ ] A 12-message fixture supplies messages 3–12. Injected retrieval, model, storage and premature end-of-stream failures never display a completed saved answer. A genuine zero-match result remains distinguishable.
- [ ] Progress counts and error messages agree with persisted facts. A temporary poll failure recovers without marking the document permanently failed.

### Verification and rollback

- Proof: L4. Reproduce A4–A8 on the old revision with synthetic fixtures. Run the same provider stubs, database transaction tests and browser interactions on the candidate. Reload each page and compare active version, score and messages with stored rows.
- Rollback: disable regeneration and new submissions if consistency fails. Repoint reads to the last complete version. Keep attempts and new records for reconciliation.

## Slice 4. Phase 2. Isolate accounts and limit spending

Build a separate secure schema using the captured application contract as reference. Exclude the guarded local legacy migration from hosted deployment.

- Depends on: slice 1, 2, 3
- Files: `supabase/migrations/`, `backend/app/database.py`, authentication dependencies, all routers, `frontend/src/lib/api.ts`, `frontend/src/app/api/` and sign-in pages.
- Change: enforce identity and ownership at the API, database, storage and job boundaries.
- User sees: a private library, personal attempts and clear limits on expensive operations.

### Tasks

1. Choose the session boundary before removing proxy routes. Document token verification, expiry, sign-out and cookie protections where applicable. Verify identity on FastAPI requests even when a Next.js route forwards them.
2. Require ownership and parent-child consistency from the first write in the empty environment. Include material versions, attempts, reviews, messages, chunks, objects and future jobs. Do not import or map legacy records.
3. Apply RLS and grants for every operation, including search RPCs and storage. Use a user-scoped client for web traffic. Remove privileged credentials from the web process and minimize worker privileges.
4. Define per-user and global budgets for upload size, daily tokens, requests and concurrent work. Reserve usage atomically before dispatch, release abandoned reservations and reconcile actual costs. Define what happens when quotas reset.
5. Add local integration tests with two accounts and anonymous sessions. Exercise reads, writes, generation, history deletion, search and storage through each supported access path. Verify sign-out clears cached private views.

### Acceptance criteria

- [ ] Protected requests without a valid session return 401. Account B can neither see nor change account A's rows, results or files. Both accounts can still use their own material.
- [ ] Before seeding, the new library is empty and has no legacy connection or objects. Two synthetic accounts have no cross-owner access or references.
- [ ] Web requests work without service-role credentials. Search and storage tests enforce the same ownership rules as ordinary tables.
- [ ] At a test quota of two jobs, three concurrent distinct submissions admit at most two. The excess receives 429 and no provider call. Replaying a request spends once. Usage resets as documented.

### Verification and rollback

- Proof: L3. Reset local Supabase, seed A and B, run the ownership and quota matrix against real policies and inspect both accounts' records and provider call counts after reload. Use L4 for access regressions.
- Rollback: disable new writes and keep access restricted. Restore a verified backup of the new environment or roll forward with a corrective migration. Never disable RLS or reconnect the legacy database.

## Slice 5. Phase 3. Make ingestion recoverable

Test resumable batches on the chosen host and estimate operating costs first. Here, a worker means the code executing a job. A separate hosted process is optional if the same recovery checks pass without it.

- Depends on: slice 4
- Files: `backend/app/routers/content.py`, `backend/app/services/`, proposed worker and jobs migrations, `frontend/src/app/api/process-video/`, `frontend/src/hooks/use-content-status.ts` and upload views.
- Change: put PDF, video and pasted transcript processing behind one durable workflow.
- User sees: real processing steps, a useful failure reason and safe retry or cancellation.

### Tasks

1. Define queued, running, succeeded, failed and cancelled states. Persist owner, input version, request ID, stage, attempts, lease expiry and safe error code. Enqueue atomically with the content record. Claim jobs exclusively and recover expired leases.
2. Build source adapters that preserve original text, language, segment times and page numbers. Keep translation separate from the original. Verify any replacement YouTube path on the deployment host before retiring the existing one. Support pasted transcripts when captions are unavailable.
3. Use short-lived, owner-limited upload authorization. Validate owner, actual bytes, file format, page count and extracted size before processing. Specify limits in one place. Give image-only PDFs a clear unsupported result until an approved OCR path is tested.
4. Split extraction, chunking, embedding and publication into repeatable stages. Check vector count and dimensions before insertion. Deduplicate by content version and chunk index, discard incomplete versions and publish ready status only after all checks pass.
5. Use asynchronous network clients or bounded execution for synchronous work. Isolate CPU-heavy PDF processing. Add timeouts, cancellation, backoff and retry ceilings. Stop permanent failures promptly. Record stage latency and usage without user text.
6. Poll a small authorized job resource with a deadline and backoff. Show actual stage, retry eligibility and cancellation. Define retention and cleanup for failed, cancelled and deleted content.

### Acceptance criteria

- [ ] Submit a text PDF, an image-only PDF, an English video, a Hindi video and a pasted transcript. Each reaches its documented outcome. Translation preserves original text and source locations.
- [ ] Files just below and above the configured limit respectively succeed and fail as documented. An unauthorized object cannot be processed. No provider call is made for a rejected upload.
- [ ] Interrupt the worker after a partial batch. After lease expiry exactly one worker resumes. There is one complete set of chunks, no duplicates and no stranded job. A short embedding batch cannot yield ready status.
- [ ] Retrying, cancelling and deleting do not revive obsolete versions. Cleanup removes abandoned objects within the documented retention window.
- [ ] Record idle and loaded readiness latency on the same staging host. With five concurrent jobs, no readiness request times out and p95 stays within the budget agreed before the run.

### Verification and rollback

- Proof: L3. Run the fixture matrix on staging with approved sample inputs. Stop only the test worker by PID, restart it, then compare the UI, job history, chunk counts and storage objects. Use L4 for interrupted-work regressions.
- Rollback: pause new submissions, drain or release leases and restore the previous compatible worker. Preserve input objects, job IDs and last complete content versions for replay.

## Slice 6. Phase 4. Verify coverage and source quality

Use the source locations, immutable versions and usage measurements from Phase 3.

- Depends on: slice 5
- Files: `backend/app/services/{ai_service,embedding_service,chunking_service,rag_service,vector_store}.py`, `backend/app/prompts/`, generation routers, chat sources and proposed `backend/evals/`.
- Change: measure what each study set covers and make answers traceable to the original source.
- User sees: coverage information, clickable page or time references and clear limits when the source cannot answer a question.

### Tasks

1. Build a labeled evaluation set using approved fixtures. Start with three documents and 15 questions per document, including late sections, multilingual material and unsupported questions. Record expected passages, pages or timestamps and valid alternatives.
2. Capture baseline top-five retrieval hit rate on answerable questions, abstention on unsupported questions, citation accuracy, section coverage, latency and cost. Record thresholds and the evaluation version before comparing candidates.
3. Consolidate generation, streaming and embedding settings behind one client interface. Validate structured responses, budget input and output tokens, limit repair attempts and tag usage by model and task. Test SDK or model changes independently.
4. Replace prefix truncation with section-aware allocation under a declared budget. Preserve original offsets across whitespace normalization and translation. Detect duplicates and include source references on questions and cards. Expose omitted sections when full coverage is impossible.
5. Treat documents and history as untrusted content, separate from system instructions. Disable unsolicited remote images. Return stable source IDs, previews and exact locations. Open the right page or seek to the matching segment. Fall back to the excerpt if playback is unavailable.
6. Persist embedding model, dimension and preprocessing version. Compare filtered exact retrieval with any proposed index or model using the same fixtures. If a change wins, build a separate index, verify it, then switch reads. Keep the old index during the rollback window.
7. Generate study schedules from learner availability and goals, mind maps from source topics and knowledge graphs from supported relationships. Save validated results per learner and preserve the last good version on failure.

### Acceptance criteria

- [ ] The evaluation report gives numerators, denominators, costs and timings for baseline and candidate. Each agreed threshold passes. Unsupported questions are scored separately from retrieval outages.
- [ ] A long fixture with unique facts in the first, middle and final sections generates material from all three when the budget permits. A deliberately constrained run reports the omissions.
- [ ] Every reference in the annotated smoke set opens the expected passage, page or segment. A whitespace-heavy sample maps back to the original text. Instructions embedded in a fixture cannot override the requested task or cause remote image loading.
- [ ] Invalid structured responses never publish. Mixed embedding versions are rejected or isolated. Any migration has a measured benefit and a tested switch back to the old version.

### Verification and rollback

- Proof: L3. Run the proposed evaluation suite on both configurations with identical fixtures. Save the comparison, inspect cited passages in the viewer and replay one failed generation. Use L4 for the 15,000-character cutoff case.
- Rollback: restore the previous prompt, model and index selection together. Keep both sets of metadata and any previously published study material.

## Slice 7. Phase 5. Simplify the application and qualify a pilot

**Phase 5 closed on 29 December 2026. GO for protected synthetic staging. NO-GO for the invitation pilot at closeout.** The [Step 32 decision](step32-phase5-closeout.md) records the qualified candidate, operating limits and release gates at that point.

The follow-up qualification records the [timed restore](step33-timed-restore.md), [synthetic-only setup on Vercel Hobby](step34-synthetic-pilot-setup.md) and [study, accessibility and failure-path results](step35-synthetic-qualification.md). The [one-person external pilot decision](one-person-pilot-decision.md) records the approved scope.

The owner confirmed the four checks and approved the supervised session on 30 December 2026. [Step 36 invitation decision](step36-invitation-decision.md)

Keep the session, job and source contracts established in Phases 2–4.

- Depends on: slice 4, 5, 6
- Files: `frontend/src/app/`, `frontend/src/components/`, `frontend/src/hooks/`, `frontend/src/lib/`, `frontend/src/types/`, backend read endpoints, CI, `README.md` and deployment notes.
- Change: reduce unnecessary data transfer and prove the main workflows on desktop and mobile.
- User sees: faster library views, accessible controls and recoverable failures across the study workflow.

### Tasks

1. Add a paginated metadata endpoint with a three-item home query, plus a study overview containing only status and aggregates. Fetch source bodies, decks and messages on demand. Define cache invalidation upon mutation, account change and sign-out.
2. Compare the API schema to client types. Resolve ID, nullable field, card and citation mismatches. Add contract tests. Retain a proxy only where it performs a documented session, processing or streaming function. Test errors and cancellation through the chosen path.
3. Separate page state, presentation and data loading. Add route error boundaries, empty states, keyboard-accessible uploads and controls, explicit destructive-action confirmation and visible focus. Prevent global shortcuts from capturing form input.
4. Remove verified unused helpers, imports, assets and redundant font loading. Consolidate shared generation and ingestion logic once regression tests cover it. Archive contradictory implementation instructions and link current setup, migration, deployment and recovery procedures.
5. Add browser tests to CI. Cover a successful PDF study session and failure paths for expired sessions, unavailable captions, retry, offline submission and interrupted chat. Evaluate a Next.js major upgrade separately from the UI refactor.
6. Define pilot capacity, error and spend thresholds, monitoring owners and a stop procedure. Rehearse restoring a release with a compatible database. Review open findings and document the go or hold decision.

### Acceptance criteria

- [ ] With a large seeded library, Home requests at most three summaries and library pages respect the page size. Neither response contains `raw_text`. The overview loads without fetching full history, answer keys or decks. Record before and after request counts and bytes.
- [ ] A browser test signs in, uploads a PDF, waits for readiness, reviews cards, submits a quiz, follows a citation, reloads and verifies saved results. Repeat on a mobile viewport and test navigation with keyboard only.
- [ ] The failure matrix preserves existing work and gives a recovery action. No critical or serious automated accessibility findings remain on the tested pages. Manual checks cover focus, gestures and shortcut conflicts.
- [ ] Clean CI, production build, current dependency scans, two-account isolation, staging provider checks and restore rehearsal all pass on the candidate. No P0 or P1 finding is open for an enabled workflow. Record pilot scope and stop conditions before inviting anyone.
- [ ] Before the first private release, exercise the full Decision 2 workflow in a browser. Reload a schedule that respects fixture availability, follow a mind map topic and a knowledge graph relationship back to supporting passages, then confirm a failed regeneration preserves all three. Verify another account cannot access them.

### Verification and rollback

- Proof: L3. Run the new Playwright suite against a seeded staging build, inspect network responses, reload the saved attempt and check its database row. Attach accessibility results, deployment revision and restore timings to the release decision.
- Rollback: stop new invitations, disable the affected route or feature and restore the last compatible build. Keep authenticated access, quota controls and stored work intact.

## Slice 8. Phase 6. Test a daily review loop

Phase 6 development and offline verification merged in PR #4 at `0bd98bd`. Use `simple-interval-v1`. Step 40 deployed the approved protected staging candidate and verified the review API and first Phase 6 backup. The first dummy learner's due date matched on two physical devices. The second learner's browser checks remain open. The seven-day pilot is on hold. [Step 40 walkthrough](step40-phase6-staging-prep.md#two-device-browser-walkthrough) [Phase 6 status](phase6-closeout.md) [Scheduler decision](phase6-review-scheduler.md)

- Depends on: slice 7
- Files: proposed review migrations, backend review service and endpoints, home and flashcard pages, test fixtures and product measurement notes.
- Change: schedule reviews from explicit recall feedback and preserve learning history across regeneration.
- User sees: a due queue, an explanation of when each card returns and a way to revisit the source of a missed concept.

### Tasks

1. Store review events by learner, card, timestamp and unique request ID. Distinguish new, due, suspended and retired cards. Define how changed cards relate to earlier versions. Do not convert legacy view counts into successful recalls.
2. Compare a simple review schedule with FSRS using fixed timestamps and documented ratings. Select one scheduler, record its version and compute due dates on the server. Define timezone and overdue behavior.
3. Build a due-today queue with Again, Hard, Good and Easy actions, keyboard equivalents, source links and clear empty states. Let learners review suggested cards from missed questions before adding them.
4. Keep review history when a set is regenerated. Deduplicate concurrent submissions. Let learners download rating history and scheduling state from Daily review. Remove a lesson's review history and schedule when the learner deletes the lesson in Library. [Review data lifecycle](phase6-review-scheduler.md#review-data-lifecycle)
5. Rehearse the pilot report with dummy data. Use the approved cohort and observation dates to measure first review, day-one and day-seven return, due reviews completed, later recall and cost per returning learner. Keep the report free of raw documents and messages. [Measurement definitions](phase6-closeout.md#measurement-and-data)

### Acceptance criteria

- [x] Fixed-clock tests verify due dates for all ratings, repeated submissions, day boundaries and overdue cards. A retry changes the schedule exactly once. A second account cannot see the first account's queue.
- [x] In the offline browser test, opening and flipping a card produces no recall event. An explicit rating persists after reload and a separate sign-in. Regeneration keeps historical reviews and excludes retired cards from the queue.
- [x] A missed quiz question can produce a source-linked suggestion without silently adding a duplicate. Export and deletion checks account for reviews, scheduling state and retained events.
- [x] A synthetic report verifies the denominators and rejects early reporting, conflicting retries and missing due snapshots. Pausing and resuming review writes preserves ordinary study, saved events and schedules.
- [ ] Before inviting the pilot cohort, check persistence and data isolation on two devices against the separately approved protected Phase 6 build.
- [ ] A pilot report includes cohort size, observation period, denominators and cost. Wait for the day-seven window before reporting returns. Record whether to continue, revise or stop. Do not equate return rate with improved recall.

### Verification and rollback

- Proof: L3. Seed two learners and a fixed clock, rate cards, advance time, replay a request, regenerate the deck and compare the queue and event log across sessions. Verify pilot aggregates against synthetic events first.
- Local verification: the [scheduler rehearsal](../supabase/rehearsal/run.py) exercises due dates, retries, account isolation, exports and deletion. The [browser rehearsal](../scripts/study_flow/reviews.py) opens Due today from Home, checks progress after reload and a fresh sign-in, downloads the history of two dummy accounts, and deletes a dummy lesson in Library.
- Rollback: block review mutations, keep ordinary study and saved history available, and restore the last compatible app build if needed. [Pause and recovery procedure](phase6-closeout.md#pause-and-recovery)

## Slice 9. Phase 7. Choose one expansion

This phase is optional. Proceed only if the pilot reveals an unmet learner need.

- Depends on: slice 8
- Files: a proposed experiment brief in `docs/`, the selected workflow, its evaluation fixtures and feature flag.
- Change: test one hypothesis before committing to a larger product expansion.
- User sees: one opt-in enhancement for a specific learning problem.

### Tasks

1. Compare bilingual revision, coding tutorials, teach-back and cross-document study against pilot feedback, data sensitivity, source fidelity, operating cost and engineering effort. Select one option or defer the phase.
2. Specify the learner group, baseline task, primary learning outcome, minimum improvement, maximum cost, duration and stop conditions. Set those values before opening the trial.
3. If approved, ship only the smallest reversible workflow to the pilot cohort. Reuse ownership, source references, budgets and review history. Compare the original and proposed workflows on the same learning objective.

### Acceptance criteria

- [ ] A recorded decision names the problem and evidence for the selected option, or explains why expansion was deferred.
- [ ] For a trial, the existing privacy, cost, source and regression checks pass. The flag can be disabled without altering existing decks or reviews.
- [ ] The final comparison reports sample size, learning outcome, cost and limitations against the preset criteria. Expand only after an explicit decision. An inconclusive result leaves the experiment off.

### Verification and rollback

- Proof: L3 for a trial. Exercise the same fixture with the flag off, on and off again. Verify the stored history remains intact and compare the measured outcomes with the brief. A deferred phase requires only the decision record.
- Rollback: turn off the experiment, stop additional collection and apply the stated retention policy. Leave the core study loop available.
