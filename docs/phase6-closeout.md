# Phase 6 development and pilot status

PR #4 is the integration point for Phase 6. Its original four commits cover the scheduler, prior session decision, daily queue, and Home entry. The follow-up milestones add export and deletion evidence (`5519499`), the browser regression in GitHub Actions (`1a95d65`), the synthetic report (`f77e383`), and the rollback rehearsal (`eec1a55`). Keep the individual commits and use a merge commit after review. The existing staging deployment belongs to the earlier single-session qualification. Phase 6 needs a separately approved protected deployment. [PR #4](https://github.com/Anupam-Sing-h/PocketProfesor/pull/4) [Step 36 decision](step36-invitation-decision.md)

| Order | Gate | Evidence |
| --- | --- | --- |
| 37 | Verify the learning loop and data lifecycle | The offline Chrome run opens Due today from Home, verifies no event from opening or flipping, retries a lost response, reloads the saved queue after a separate sign-in, and checks the source link, quiz suggestion, retired receipt, export and owner-only deletion. The PostgreSQL rehearsal reads back the event and schedule rows. |
| 38 | Rehearse the report and pause procedure | The checked-in fixture covers retries, missing observations, time boundaries, account membership, recall coverage and reconciled cost. The PostgreSQL rehearsal verifies suspension and tests pausing and reopening review writes while study and export remain available. |
| 39 | Review PR #4 before merging | Confirm both GitHub Actions jobs pass on the final PR head and open the offline study-flow artifact. Review the database changes and the rollback procedure. Preserve the commit history when merging. |
| 40 | Qualify a protected candidate after release approval | Pin the commit and hosting build. Use two dummy accounts on two devices. Verify save and reload, isolation and deletion, then check access protection, backups and the meter against that candidate. |
| 41 | Start and evaluate the pilot after separate approval | Record the opt-in cohort and dates, check the daily inputs and wait until all of day seven has closed. Report counts, denominators, the observation period, and whether to continue, revise or stop. |

Local checks passed with 175 Python tests, one skip and 33 subtests. The PostgreSQL rehearsal passed on the disposable fixture, including the ACL pause, receipt replay and due-date readback. The release workflow archives the offline browser results and screenshots. Individual history downloads stay out of CI artifacts. [Offline browser test](../scripts/study_flow/reviews.py) [PostgreSQL rehearsal](../supabase/rehearsal/run.py) [Release checks](../.github/workflows/release.yml)

## Measurement and data

Before opening access, fix the cohort list, the UTC start date, and the recall prompts and scoring criteria. Use fresh opt-in accounts and restrict collection to the supplied dummy lessons. Set the last included day to the start day plus seven, then close the report at 00:00 UTC the following day. This gives learners all of day zero to start and all of day seven to return.

| Measure | Numerator and denominator |
| --- | --- |
| First review | Cohort members who saved at least one explicit rating on day zero, divided by all cohort members. |
| Day-one and day-seven return | Day-zero reviewers who saved a rating on the named UTC date, divided by day-zero reviewers. Give the count that returned on any of days one through seven separately. |
| Due reviews completed | Each learner and stable card due at the UTC day boundary contributes one obligation for the day. Count it completed once if the learner explicitly rates it that UTC date. Include new cards already present at the boundary. Cards that first become due later in the day contribute to the next snapshot if still due. A retirement after the snapshot leaves that day's denominator fixed. |
| Later recall | At the day-seven session, score the first unassisted answer to each planned prompt before revealing the card. Accuracy is correct answers divided by attempted prompts. Coverage is attempted divided by planned prompts. Keep missed sessions as unattempted probes. Self-rated recall and returning to the app do not establish improved recall. |
| Cost per returning learner | Reconciled incremental pilot cost in USD divided by day-zero reviewers who rated on any later observation day. Reconcile provider billing and hosting costs for the window. Budget reservations are caps and may differ from actual spend. Use zero only when confirmed and leave cost blank if it cannot be reconciled. |

The operator records a UTC-boundary snapshot for each observation day using the full account-scoped `active_flashcard_reviews` rows for the cohort. Select cards with a null due date or a due timestamp at or before the boundary. Keep an empty snapshot when the cohort has no due cards. If a snapshot is missed, report the gap. A later queue cannot establish which cards were due earlier.

Build the input using the account-scoped rating receipts and the planned recall score sheet. Map the learners and cards to opaque identifiers used consistently across the input. Use stable card IDs and account-scoped request IDs to join reviews and suppress retries. Keep the cohort mapping and individual rows in approved private storage and remove them according to the pilot retention policy. Record only aggregate results in the decision. Exclude lesson text, answers, messages and account contact details from the reporting dataset. [Retention plan](one-person-pilot-decision.md#scope-and-ownership)

Run the offline report with `python scripts/phase6_pilot_report.py scripts/fixtures/phase6-pilot.json`. The synthetic output has 2 first reviewers out of 4, 1 return out of 2 on each checkpoint day, 4 of 5 due obligations completed, and 1 correct response out of 2 attempted across 3 planned prompts. It exercises a fictional $0.25 attributed cost. Zero denominators remain visible and unavailable cost is `null`. [Fixture](../scripts/fixtures/phase6-pilot.json) [Release tests](../scripts/test_phase6_pilot_report.py)

## Pause and recovery

The existing stop procedure applies to the protected pilot. Close tester access first if the problem involves exposure, real data, an unexpected charge, missing backups or an unavailable core workflow. Record the deployed revision, the time of the stop and the evidence. [Stop and restart procedure](step32-phase5-closeout.md#stop-and-restart)

For a review-specific incident, the operator can pause review writes by revoking execute permissions from `authenticated` on these functions in one transaction. Use the last compatible app revision if the review UI needs to be withdrawn. Leave the additive migrations and saved data in place. Ordinary flashcard study and review-history export still work while the review writes are paused.

```sql
BEGIN;
REVOKE EXECUTE ON FUNCTION
    public.record_flashcard_review(uuid, bigint, uuid, uuid, text),
    study_private.record_flashcard_review(uuid, bigint, uuid, uuid, text),
    public.add_quiz_review_card(uuid, uuid, bigint),
    study_private.add_quiz_review_card(uuid, uuid, bigint)
FROM authenticated;
COMMIT;
```

Before reopening, verify ordinary study and export, confirm the original review rows and due dates, and fix the cause of the stop. With owner approval, grant execute on those same four functions back to `authenticated` in one transaction. Replay a known receipt and verify one new rating and its due date with a dummy account before restoring tester access. If recovering a snapshot, reconcile lesson and account deletions and meter records before reopening. [Database rehearsal](../supabase/rehearsal/reviews.py)
