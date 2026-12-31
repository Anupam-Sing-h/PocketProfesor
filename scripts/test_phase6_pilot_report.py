import json
from pathlib import Path

import pytest
from phase6_pilot_report import summarize


@pytest.fixture
def dataset():
    return json.loads(Path(__file__).with_name("fixtures").joinpath("phase6-pilot.json").read_text(encoding="utf-8"))


def test_pilot_report_counts_retries_daily_obligations_return_and_recall_separately(dataset):
    assert summarize(dataset) == {
        "start_day_utc": "2027-01-02",
        "end_day_utc_exclusive": "2027-01-10",
        "scheduler": "simple-interval-v1",
        "cohort_size": 4,
        "accepted_ratings": 6,
        "first_review": {"numerator": 2, "denominator": 4},
        "day_one_return": {"numerator": 1, "denominator": 2},
        "day_seven_return": {"numerator": 1, "denominator": 2},
        "returning_learners": 1,
        "daily_due_completion": {"numerator": 4, "denominator": 5},
        "later_recall_coverage": {"numerator": 2, "denominator": 3},
        "later_recall_accuracy": {"numerator": 1, "denominator": 2},
        "cost_usd_nanos": 250000000,
        "cost_per_returning_learner_usd_nanos": "250000000",
    }


def test_open_or_out_of_window_data_is_rejected(dataset):
    dataset["as_of"] = "2027-01-09T23:59:59.999999Z"
    with pytest.raises(ValueError, match="full day-seven UTC window"):
        summarize(dataset)
    dataset["as_of"] = "2027-01-10T00:00:00Z"
    dataset["ratings"][-1]["reviewed_at"] = dataset["as_of"]
    with pytest.raises(ValueError, match="inside the observation window"):
        summarize(dataset)
    dataset["ratings"][-1]["reviewed_at"] = "2027-01-09T23:59:59"
    with pytest.raises(ValueError, match="must include a UTC offset"):
        summarize(dataset)


def test_conflicting_retries_foreign_learners_and_text_are_rejected(dataset):
    retry = dataset["ratings"][1]
    retry["rating"] = "easy"
    with pytest.raises(ValueError, match="conflicting ratings"):
        summarize(dataset)
    retry.update(rating="again", learner_id="staff")
    with pytest.raises(ValueError, match="outside the cohort"):
        summarize(dataset)
    retry.update(learner_id="L1", raw_document="dummy text")
    with pytest.raises(ValueError, match="Expected exactly these fields"):
        summarize(dataset)


def test_missing_or_duplicate_snapshots_are_rejected(dataset):
    first = dataset["due_snapshots"][0]
    first["cards"].append(first["cards"][0])
    with pytest.raises(ValueError, match="appears twice"):
        summarize(dataset)
    first["cards"].pop()
    missing = dataset["due_snapshots"].pop()
    with pytest.raises(ValueError, match="Supply every daily due snapshot"):
        summarize(dataset)
    dataset["due_snapshots"].append(first)
    with pytest.raises(ValueError, match="one due snapshot"):
        summarize(dataset)
    dataset["due_snapshots"][-1] = missing
    assert summarize(dataset)["daily_due_completion"] == {"numerator": 4, "denominator": 5}


def test_unknown_cost_and_zero_denominators_remain_explicit(dataset):
    dataset.update(ratings=[], recall_checks=[], cost_usd_nanos=0)
    empty = summarize(dataset)
    assert empty["day_seven_return"] == {"numerator": 0, "denominator": 0}
    assert empty["later_recall_accuracy"] == {"numerator": 0, "denominator": 0}
    assert empty["cost_usd_nanos"] == 0
    assert empty["cost_per_returning_learner_usd_nanos"] is None


@pytest.mark.parametrize(("cost", "per_returner"), [(None, None), (0, "0")])
def test_a_confirmed_free_pilot_is_distinct_from_unreconciled_cost(dataset, cost, per_returner):
    dataset["cost_usd_nanos"] = cost
    report = summarize(dataset)
    assert report["cost_usd_nanos"] == cost
    assert report["cost_per_returning_learner_usd_nanos"] == per_returner
