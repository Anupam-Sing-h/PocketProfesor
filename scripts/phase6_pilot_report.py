"""Summarize a closed Phase 6 pilot from a minimal, offline JSON dataset."""

import argparse
import json
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path

RATINGS = {"again", "hard", "good", "easy"}


def fields(record, *expected):
    if not isinstance(record, dict) or record.keys() != set(expected):
        raise ValueError(f"Expected exactly these fields: {', '.join(expected)}.")


def timestamp(value):
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("Timestamps must include a UTC offset.")
    return instant.astimezone(UTC)


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator}


def summarize(data):
    fields(data, "start_day_utc", "as_of", "cohort", "ratings", "due_snapshots", "recall_checks", "cost_usd_nanos")
    start = date.fromisoformat(data["start_day_utc"])
    days = [start + timedelta(days=offset) for offset in range(8)]
    end = days[-1] + timedelta(days=1)
    if timestamp(data["as_of"]).date() < end:
        raise ValueError("The full day-seven UTC window must close before reporting.")

    cohort = set(data["cohort"])
    if not cohort or len(cohort) != len(data["cohort"]):
        raise ValueError("The cohort must contain distinct learner IDs.")

    def learner(record):
        owner = record["learner_id"]
        if owner not in cohort:
            raise ValueError("A record refers to a learner outside the cohort.")
        return owner

    receipts = {}
    reviewed_cards = set()
    reviewers = {day: set() for day in days}
    for event in data["ratings"]:
        fields(event, "learner_id", "card_id", "request_id", "reviewed_at", "rating")
        owner = learner(event)
        instant = timestamp(event["reviewed_at"])
        day = instant.date()
        if day not in reviewers or event["rating"] not in RATINGS:
            raise ValueError("Expected an explicit rating inside the observation window.")
        key = (owner, event["request_id"])
        receipt = (event["card_id"], instant, event["rating"])
        if receipts.setdefault(key, receipt) != receipt:
            raise ValueError("A learner's request ID matches conflicting ratings.")
        reviewers[day].add(owner)
        reviewed_cards.add((day, owner, event["card_id"]))

    snapshot_days = set()
    due_cards = set()
    for snapshot in data["due_snapshots"]:
        fields(snapshot, "day_utc", "cards")
        day = date.fromisoformat(snapshot["day_utc"])
        if day not in reviewers or day in snapshot_days:
            raise ValueError("Expected one due snapshot per observation day.")
        snapshot_days.add(day)
        for card in snapshot["cards"]:
            fields(card, "learner_id", "card_id")
            key = (day, learner(card), card["card_id"])
            if key in due_cards:
                raise ValueError("A card appears twice in the same learner's due snapshot.")
            due_cards.add(key)
    if snapshot_days != set(days):
        raise ValueError("Supply every daily due snapshot, including empty days.")

    recall_checks = {}
    for check in data["recall_checks"]:
        fields(check, "learner_id", "check_id", "correct")
        key = (learner(check), check["check_id"])
        result = check["correct"]
        if key in recall_checks or (result is not None and type(result) is not bool):
            raise ValueError("Each planned recall check must have one true, false or null result.")
        recall_checks[key] = result
    attempted = sum(result is not None for result in recall_checks.values())
    correct = sum(result is True for result in recall_checks.values())

    starters = reviewers[start]
    returning = starters.intersection(set.union(*(reviewers[day] for day in days[1:])))
    cost = data["cost_usd_nanos"]
    if cost is not None and (type(cost) is not int or cost < 0):
        raise ValueError("Cost must be a reconciled nonnegative integer in USD nanos, or null.")
    per_returner = str(Fraction(cost, len(returning))) if cost is not None and returning else None
    return {
        "start_day_utc": start.isoformat(),
        "end_day_utc_exclusive": end.isoformat(),
        "scheduler": "simple-interval-v1",
        "cohort_size": len(cohort),
        "accepted_ratings": len(receipts),
        "first_review": ratio(len(starters), len(cohort)),
        "day_one_return": ratio(len(starters & reviewers[days[1]]), len(starters)),
        "day_seven_return": ratio(len(starters & reviewers[days[7]]), len(starters)),
        "returning_learners": len(returning),
        "daily_due_completion": ratio(len(due_cards & reviewed_cards), len(due_cards)),
        "later_recall_coverage": ratio(attempted, len(recall_checks)),
        "later_recall_accuracy": ratio(correct, attempted),
        "cost_usd_nanos": cost,
        "cost_per_returning_learner_usd_nanos": per_returner,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    try:
        report = summarize(json.loads(args.dataset.read_text(encoding="utf-8")))
    except (OSError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
