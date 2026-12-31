# Phase 6 review scheduler decision

Use `simple-interval-v1` for the first daily review queue. Its fixed rules fit a pilot centered on daily study and are easy to explain from the saved rating. In the fixed-clock comparison, it had one card due by the following evening, compared with four under Py-FSRS. It accumulated five due cards before the overdue review, compared with three under Py-FSRS. The fixture measures scheduled workload. Learner recall and retention require separate evidence.

## Review events

`POST /flashcard-review-events` accepts `content_id`, `stable_card_id`, the displayed deck's `version_id`, a `request_id` UUID, and `again`, `hard`, `good`, or `easy`. PostgreSQL gets the learner from the authenticated account and takes the review timestamp after acquiring the locks. One transaction writes the event and its updated due date. A matching retry returns the saved receipt with its original timestamp and due date. Reusing the same request ID in that account for a different card, version, or rating returns 409. The same UUID can be used independently by another account.

An exact question and answer pair within a lesson keeps its stable ID when the deck is regenerated, even if the card moves or its difficulty label changes. A changed question or answer starts with a new ID. A card removed from the active deck leaves the active review rows while its review events retain their original deck version. An exact pair that returns later resumes its schedule. The current active review rows use a null due date for a new card. Existing progress counts stay available as study activity. Rated history starts with explicit submissions.

A card on the current deck is suspended while its lesson is unavailable. The learner can still export its history. Once the lesson is ready, the card returns with the same due date. A retired card is absent from the current deck. Manual per-card suspension is outside the first queue.

## Review data lifecycle

Use **Download review history** in Daily review to get a versioned JSON snapshot for the signed-in account. It contains saved ratings, including retired cards, and their scheduling state. The file identifies cards by lesson ID, stable card ID and deck version. Lesson text, card text and chat are outside this export. Keep any downloaded copy private.

Review events and schedules remain in the active database until the owning lesson or account is deleted. Deck regeneration retains earlier receipts, and a retired card leaves the due queue. **Delete Permanently** in Library deletes the lesson and cascades to its review events and scheduling state. Replaying an earlier rating for the deleted lesson returns 404. The pilot recovery policy allows encrypted snapshots to retain previously captured data for up to 30 days. Before restoring access from a snapshot, reapply lesson and account deletions made after that snapshot. [Pilot retention policy](one-person-pilot-decision.md#scope-and-ownership)

## Scheduler rules and fixtures

Again resets the interval and schedules ten minutes after the review. Hard rounds 1.2 times the previous interval up to a whole day, with a one-day minimum. Good doubles the interval with a two-day minimum. Easy triples it with a four-day minimum. Day intervals are capped at 365 days. A day is 24 elapsed hours, and overdue or early reviews start the next interval at the server review time. A card becomes due at its exact UTC timestamp. Midnight only changes the date used to group cards for display.

Both schedulers received the same card IDs, ratings and UTC timestamps. The comparison uses `fsrs==6.3.5` with the upstream default parameters, 90% target retention, one- and ten-minute learning steps, a ten-minute relearning step, and interval fuzzing disabled. [Py-FSRS v6.3.5](https://github.com/open-spaced-repetition/py-fsrs/tree/v6.3.5)

All timestamps below are UTC in 2027.

| Card and rating | Reviewed | Simple due | FSRS due |
| --- | --- | --- | --- |
| New A, Again | Jan 2 23:55 | Jan 3 00:05 | Jan 2 23:56 |
| New B, Hard | Jan 2 23:55 | Jan 3 23:55 | Jan 3 00:00:30 |
| New C, Good | Jan 2 23:55 | Jan 4 23:55 | Jan 3 00:05 |
| New D, Easy | Jan 2 23:55 | Jan 6 23:55 | Jan 10 23:55 |
| New E, Good | Jan 3 00:00 | Jan 5 00:00 | Jan 3 00:10 |
| A, Good after Again | Jan 3 00:05 | Jan 5 00:05 | Jan 3 00:15 |
| C, repeated Good | Jan 5 23:55 | Jan 9 23:55 | Jan 19 23:55 |
| C, Hard after a gap | Jan 10 23:55 | Jan 15 23:55 | Feb 4 23:55 |
| D, Again after a lapse | Jan 12 23:55 | Jan 13 00:05 | Jan 13 00:05 |
| D, Good after the lapse | Jan 13 00:05 | Jan 15 00:05 | Jan 14 00:05 |

The fixture counts cards once they have entered the review sequence and includes ratings submitted at the checkpoint before counting cards due.

| Checkpoint (UTC) | Simple due count | FSRS due count |
| --- | ---: | ---: |
| Jan 3 00:00 | 0 | 1 |
| Jan 3 00:05 | 0 | 2 |
| Jan 3 23:55 | 1 | 4 |
| Jan 5 00:00 | 3 | 4 |
| Jan 10 23:54:59 | 5 | 3 |
| Jan 13 00:04:59 | 3 | 3 |

## Local verification

From the repository root on Windows, install `fsrs==6.3.5` in the backend virtual environment and run `backend/.venv/Scripts/python.exe -B supabase/rehearsal/run.py --reviews`. The runner uses the cached rehearsal image `sha256:3cf4351ead31eae669cbb78b3cd02b4ac69c9d8e188050ff77bbbd2c57c54699` with networking disabled. It upgrades two accounts with preexisting decks and view counts and applies the review history migration. It uses FastAPI and PostgREST for submissions and reads, then reads the rows back independently in PostgreSQL.

The rehearsal returned one receipt and one two-day schedule for simultaneous retries. It rejected cross-account access, allowed the same request ID in two accounts, rejected direct table writes, and proved that a forced schedule write failure rolls back its event. It then retried the failed request successfully. It stored all four ratings and verified that regeneration copied the unchanged card's schedule, retained three earlier receipts, and removed a previously rated replacement from the active queue. A fixed-clock check also verified a 24-hour interval across the New York daylight saving transition.

The history rehearsal compares each account's JSON with its PostgreSQL rows, including the earlier deck version. It then checks that deleting one learner's lesson clears both review tables for that learner, leaves the other learner's data available, and prevents a rating retry from recreating the deleted rows. It also pauses review writes and confirms that ordinary study and export still work before reopening reviews. The UI rehearsal uses dummy accounts and a separate browser sign-in. A hosted device check belongs to a separately approved candidate. [Phase 6 status and pilot runbook](phase6-closeout.md)

The scheduler milestone is on `feat/phase-6-review-scheduler` at commit `d6a942f`, based on `dbab7aa`. Verification used the local migration and API. The Step 36 decision records the later owner approval for the hosted session. [Step 36 owner confirmation](step36-invitation-decision.md#owner-confirmation-for-external-access)
