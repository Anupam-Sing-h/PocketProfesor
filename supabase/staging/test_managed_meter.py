"""Offline tests for the managed meter readback."""

from datetime import date, timedelta

import pytest
from managed_meter import MeterCheckFailed, check_usage

TODAY = date(2026, 12, 21)
YESTERDAY = TODAY - timedelta(days=1)
OWNERS = ("A", "B", "")


class UsageReadback:
    def __init__(self, rows, *, day=TODAY, active=False):
        self.rows = rows
        self.day = day
        self.active = active

    def execute(self, statement, parameters=()):
        if "SELECT (clock_timestamp() AT TIME ZONE 'UTC')::date" in statement:
            self.result = [(self.day,)]
            return self
        if "FROM study_usage.daily_usage WHERE day = %s AND owner = ANY(%s)" in statement:
            day, owners = parameters
            self.result = [row[1:] for row in self.rows if row[0] == day and row[1] in owners]
            return self
        assert "FROM study_usage.work" in statement
        self.result = [(not self.active,)]
        return self

    def fetchone(self):
        return self.result[0]

    def fetchall(self):
        return self.result


def test_usage_accepts_historical_rows_and_checks_current_totals():
    db = UsageReadback(
        [
            (YESTERDAY, "", 6, 6, 102, 0),
            (TODAY, "A", 1, 1, 17, 0),
            (TODAY, "", 1, 1, 17, 0),
        ]
    )
    check_usage(db, TODAY, OWNERS, (1, 0, 1))


@pytest.mark.parametrize(
    "current",
    [
        (TODAY, "", 1, 1, 17, 0),
        (TODAY, "", 0, 0, 1, 0),
    ],
)
def test_usage_rejects_shared_usage_before_generation(current):
    with pytest.raises(MeterCheckFailed, match="Durable meter totals"):
        check_usage(UsageReadback([current]), TODAY, OWNERS, (0, 0, 0))


def test_usage_rejects_active_work_and_midnight_rollover():
    with pytest.raises(MeterCheckFailed, match="active lease"):
        check_usage(UsageReadback([], active=True), TODAY, OWNERS, (0, 0, 0))
    with pytest.raises(MeterCheckFailed, match="midnight"):
        check_usage(UsageReadback([], day=TODAY), YESTERDAY, OWNERS, (0, 0, 0))
