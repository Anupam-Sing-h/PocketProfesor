# Protected pilot candidate qualification

**30 December 2026. The two dummy lessons passed local content qualification. The invitation remains on hold.** The build contains commit `a3fc44c75ede3a9c19cbc110f23f5ff0923b769a` on `feat/phase-5-pilot-qualification`. No external access was granted and Phase 6 has not started. [Step 36 decision](step36-invitation-decision.md)

## Dummy study outputs

The synthetic provider recognizes the supplied Coordinate garden and Lumen filter practice lessons from their source passages. Each has distinct flashcards and quiz questions, two source-specific practice tasks, separate mind-map explanations, a graph that explains the relationship, and chat replies grounded in the lesson. The two lessons use the deterministic provider and made zero live calls. Short unrecognized sources can return insufficient evidence for study questions. The graph requires a supported relationship.

The browser submitted all seven output types per lesson through the application proxy to the isolated FastAPI, PostgreSQL and Auth fixture. All eight structured outputs reopened with their original saved payloads. Both graded quizzes scored 8/8. The independent reviewer checked 14 outputs and scored 72/72 accurate units and 43/44 supported citation occurrences. The coordinate schedule cites the first passage unnecessarily for its second task. The reviewer found no critical errors. These results cover the two supplied dummy lessons. [Step 35 scoring rubric](step35-synthetic-qualification.md#independent-source-scoring) [Step 36 baseline](step36-pilot-readiness.md#2-source-specific-study-outputs)

## Local browser and recovery

The local production frontend build is `6bfe3bd9-ddbb-467a-aab0-315bfdf89cfd-a7b7c824bd1848d5b3eae9bb3155fc5ea60b4ee1206e04641673e5ed7c0075de`. The backend suite passed 155 tests and the frontend suite passed 89. The Windows NVDA and Chrome runs covered the sign-in form, file selection, offline and expired-session messages, quiz and chat feedback. The local flows resumed an interrupted dummy PDF import and recovered saved flashcards, quiz attempts and chat replies. A separate keyboard run recovered a saved graph after losing the generation response and opened its PDF citation. The NVDA log did not confirm speech for that graph citation. Both modal tab cycles kept focus inside the dialog, and closing chat history restored focus to its trigger. The History trigger references the drawer while it is open.

The 24 axe scans reported zero violations. Manual sampling measured at least 6.28:1 for the flagged chat-history text. The flashcard and ready-lesson manual contrast checks still need visible samples on the pilot build. Safari with VoiceOver on iOS still needs a native device.

An isolated restore used the exact backend image at `sha256:ae3de6d3b9cf1573f456cd2f193f9e7555da0df48f092196b72526f6d981e5ba`. The snapshot was 25.1 seconds old at the start. Restore and readback took 22.8 seconds. Both dummy accounts signed in, the second account could not read the owner's saved material, and the restored private PDF bytes matched. All 18 tables and eight migrations were recovered. The four meter tables matched their source checksums and retained 32 work rows, 21 daily usage rows, nine PDF batch rows and zero spend reservations. The capture was read-only on hosted staging. [Previous restore targets](step33-timed-restore.md)

The local Windows task **PocketProfesor Synthetic Staging Backup** completed a test run with exit code 0 and wrote separate encrypted database and PDF files. It is set for 05:30 local time daily with a 30-day retention window. The next run is 31 December 2026 at 05:30. It uses the current Windows account and requires that account to be signed in. Anupam should check for a completed receipt before a test session and pause if the recovery point is more than 24 hours old. The first scheduled run is still pending. Local receipts and the task log are in `.proof/pilot-candidate/`.

## Hosted follow-up

Anupam authorized the private GHCR publication and protected Vercel upload. The [hosted desktop pilot release](pilot-hosted-release.md) records the deployed revision, the owner-approved desktop scope and setting change, the pending chat replay, and the invitation procedure. Start Slice 8 on a separate branch after the pilot is approved. [Slice 8](ROADMAP.md#slice-8-phase-6-test-a-daily-review-loop)
