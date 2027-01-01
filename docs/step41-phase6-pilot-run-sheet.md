# Step 41. Phase 6 pilot run sheet

**On hold.** This is a proposed operating plan. Anupam Singh must approve the start separately after confirming the participant, the UTC window and the preflight results. Step 40 qualified protected staging at `0bd98bd`. Use the exact Phase 6 candidate with `simple-interval-v1`. [Protected candidate](https://pocketprofessor-staging-6hpldm8yq.vercel.app/) [Step 40 evidence](step40-phase6-staging-prep.md#staging-release-evidence)

## Cohort and coverage

| Decision | Proposed plan |
| --- | --- |
| Cohort | One opt-in adult using the supplied synthetic **Coordinate garden** lesson. Record consent, the learner's availability and contact details in the private roster. Use `L1` in the report. |
| Test accounts | Set up one fresh, restricted learner account and keep a separate dummy account for isolation checks. Exclude both Step 40 walkthrough accounts and the isolation account from the report. |
| Access | Use individual protected Vercel access when separately approved. Keep app registration closed. Use only synthetic material and zero live provider calls. |
| Owner | Anupam Singh owns approval, access, backup checks, stopping and restarting. He runs the daily check unless he names another operator. Confirm coverage for every UTC snapshot and the recall session. Pause if nobody can cover the window. |
| Limits | One active import and one active generation or chat for the learner, PDFs up to 4 MiB, and no paid provider use. Confirm the existing staging ceilings of 20 provider attempts per account and 20 shared per UTC day at preflight. |

[Scope and retention](one-person-pilot-decision.md#scope-and-ownership) [Session limits](step36-invitation-decision.md#owner-confirmation-for-external-access)

## Proposed UTC window

Use 11–18 January 2027 as a draft window. Confirm availability before accepting the dates. After approval and before day zero, prepare the supplied lesson and its active flashcard deck in the fresh learner account. Verify that the deck is unrated. If the deck, approval or coverage comes too late for the first midnight snapshot, move the whole window.

| Day | Date UTC | Action |
| --- | --- | --- |
| 0 | 11 January | Capture the first snapshot at 00:00 UTC. Have the learner open the lesson and use **Due today** to rate a card after attempting recall. |
| 1 | 12 January | Capture the snapshot. Use saved rating receipts to measure return. |
| 2–6 | 13–17 January | Capture one snapshot at 00:00 UTC each day. Check staging protection, readiness, backup age and the meter ledger. |
| 7 | 18 January | Capture the final snapshot at 00:00 UTC. Run the recall prompts before the learner opens the lesson or flips a review card. Keep the full UTC day open for return measurement. |
| Close | 19 January at 00:00 | End observation, close tester access, reconcile costs and produce the aggregate report. |

## Before any start approval

- [ ] Confirm the opt-in learner, the UTC session times, the operator for each snapshot and who can revoke access. Record approval separately from the docs merge.
- [ ] Check the pinned candidate and rollback pair against Step 40. Verify that anonymous requests are challenged, authorized saved-study reads work, and registration is closed.
- [ ] Verify an encrypted backup under 24 hours old that includes both review tables and private Storage. Check the stop and restore instructions and preserve the four meter tables.
- [ ] Repeat the protected check on the second physical device with the two dummy accounts. Confirm account A's saved due time in its export, even if the card is overdue. Check that account B cannot see account A's card or history. Record the result before inviting the participant.
- [ ] Verify the reported staging limits, deterministic synthetic provider and no active metered work. Rehearse the report with the checked-in synthetic fixture.

[Rollback checks](step40-phase6-staging-prep.md#rollback-checks) [Review pause and recovery](phase6-closeout.md#pause-and-recovery)

## Daily recording

At 00:00 UTC on days 0 through 7, capture the full active review rows for the enrolled learner through the authorized read-only staging connection. Scope `active_flashcard_reviews` to the learner and include cards with a null due time or one at or before the boundary. Store only opaque learner and card IDs in the snapshot. Record an empty snapshot when no card is due. If a snapshot is missed, record the gap. A later queue cannot recover that day's due list, and the report requires all eight snapshots.

Use the server rating time and retain one receipt per account-scoped request ID. Record the snapshot time, card count, access and readiness result, backup age, meter result, and any incident in the private operator log. Check access, readiness, backup age and the meter ledger daily, before each supervised session and after any separately approved release change. Keep the roster and individual review exports out of Git. [Measurement definitions](phase6-closeout.md#measurement-and-data)

## Day-seven recall prompts

Use the same three prompts for the learner. Record the first unassisted answer before showing the card or source. Accept equivalent wording. Score each planned check `true` for correct, `false` for an attempted incorrect answer or `null` if unattempted. Keep the scoring key with the operator and retain the scores without the raw answers.

| Check ID | Ask | Score as correct when |
| --- | --- | --- |
| `grid-horizontal` | Which number in `(3, 2)` determines the horizontal position? | The learner identifies the first number, `3`, or the x-coordinate. |
| `grid-negative-y` | From the origin, which direction does a negative y-coordinate move you? | The learner answers down. |
| `grid-zero-y` | On which axis does `(3, 0)` lie? | The learner identifies the x-axis or horizontal axis. |

[Synthetic Coordinate garden source](../backend/app/services/synthetic_lessons.py)

## Stop and report

Anupam Singh can stop the pilot and revoke tester access. Stop immediately for exposure, a cross-account read, real data submission, an unexpected provider call or charge, an inconsistent meter ledger, or a missed recovery target. Stop if readiness or a core flow fails twice five minutes apart. Use the documented review pause for a review-specific incident. Record what happened and verify saved history and meter records before seeking restart approval. [Stop and restart](step32-phase5-closeout.md#stop-and-restart) [Review pause](phase6-closeout.md#pause-and-recovery)

After all of day seven closes, run `python scripts/phase6_pilot_report.py <private-input.json>` if all eight snapshots are present. Report counts and denominators for first review, returns on days one and seven, due reviews completed, and recall accuracy and coverage. Report reconciled cost per returning learner when available. If a snapshot is missing, identify the missing date and record the window as incomplete. Leave the full-window due-review estimate blank. Include the observation dates and any incidents. With one learner, use the findings to decide whether to continue, revise or stop the workflow. Apply the existing deletion and encrypted backup retention targets. [Report rehearsal fixture](../scripts/fixtures/phase6-pilot.json) [Recovery and retention](step32-phase5-closeout.md#data-handling-and-recovery)
