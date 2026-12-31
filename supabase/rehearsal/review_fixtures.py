"""Shared fixed-clock inputs for the SQL scheduler and Py-FSRS."""

from datetime import datetime

# Each item is a card, a rating, and the UTC time the learner submitted it.
REVIEWS = (
    ("new again", "again", "2027-01-02T23:55:00+00:00"),
    ("new hard", "hard", "2027-01-02T23:55:00+00:00"),
    ("new good", "good", "2027-01-02T23:55:00+00:00"),
    ("new easy", "easy", "2027-01-02T23:55:00+00:00"),
    ("midnight", "good", "2027-01-03T00:00:00+00:00"),
    ("new again", "good", "2027-01-03T00:05:00+00:00"),
    ("new good", "good", "2027-01-05T23:55:00+00:00"),
    ("new good", "hard", "2027-01-10T23:55:00+00:00"),
    ("new easy", "again", "2027-01-12T23:55:00+00:00"),
    ("new easy", "good", "2027-01-13T00:05:00+00:00"),
)

CHECKPOINTS = (
    "2027-01-03T00:00:00+00:00",
    "2027-01-03T00:05:00+00:00",
    "2027-01-03T23:55:00+00:00",
    "2027-01-05T00:00:00+00:00",
    "2027-01-10T23:54:59+00:00",
    "2027-01-13T00:04:59+00:00",
)


def compare_with_fsrs():
    from importlib.metadata import version

    from fsrs import Card, Rating, Scheduler

    assert version("fsrs") == "6.3.5", "Install fsrs==6.3.5 for this comparison"
    scheduler = Scheduler(enable_fuzzing=False)
    cards = {}
    due_times = []
    for name, rating, timestamp in REVIEWS:
        now = datetime.fromisoformat(timestamp)
        if name not in cards:
            cards[name] = Card(card_id=len(cards) + 1, due=now)
        cards[name], _ = scheduler.review_card(cards[name], Rating[rating.capitalize()], review_datetime=now)
        due_times.append(cards[name].due.isoformat())
    return due_times


def queue_sizes(due_times):
    sizes = []
    for cutoff in CHECKPOINTS:
        current = {}
        for (card, _, reviewed_at), due_at in zip(REVIEWS, due_times, strict=True):
            if reviewed_at > cutoff:
                break
            current[card] = due_at
        sizes.append(sum(due_at <= cutoff for due_at in current.values()))
    return sizes
