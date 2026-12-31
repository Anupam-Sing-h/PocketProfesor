"""Exercise a snapshot from one disposable Phase 6 database on a second database."""

import json
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from api_check import CONTROL, LESSON
from backup import (
    METER,
    capture_database,
    digest,
    dump_table,
    restore_database,
    settings,
    table_info,
)
from psycopg import IsolationLevel, sql
from psycopg.types.json import Jsonb
from reviews import ORIGINAL, seed

REGENERATED = [ORIGINAL[0], {"front": "What is the origin?", "back": "(0, 0)", "difficulty": "easy"}]


def act_as(db, owner):
    db.execute("SET LOCAL ROLE authenticated")
    db.execute("SELECT set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": owner}),))


def active_cards(db):
    return db.execute("SELECT stable_card_id, version_id, due_at FROM active_flashcard_reviews ORDER BY stable_card_id").fetchall()


def rate(db, card, version, request, rating):
    return db.execute("SELECT public.record_flashcard_review(%s, %s, %s, %s, %s)",
                      (LESSON, card, version, request, rating)).fetchone()[0]


def export(db):
    result = db.execute("SELECT public.export_flashcard_review_history()").fetchone()[0]
    result.pop("exported_at")
    return result


def read_reviews():
    accounts = {}
    for owner in (LESSON, CONTROL):
        with psycopg.connect() as db:
            act_as(db, owner)
            accounts[owner] = {
                "history": export(db),
                "active": [[str(card), str(version), due.isoformat() if due else None]
                           for card, version, due in active_cards(db)],
            }
    return accounts


def read_meter(snapshot):
    with psycopg.connect() as db:
        settings(db)
        db.execute("SET LOCAL ROLE study_meter")
        for meter in METER:
            name = f"study_usage.{meter}"
            columns, primary = table_info(db, name)
            assert digest(dump_table(db, name, columns, primary)) == snapshot["tables"][name]["sha256"]
            assert db.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("study_usage", meter))).fetchone() == (1,)


def take_snapshot():
    with psycopg.connect() as db:
        db.read_only = True
        db.isolation_level = IsolationLevel.REPEATABLE_READ
        return capture_database(db)


def capture():
    seed()
    with psycopg.connect() as db:
        for owner in (LESSON, CONTROL):
            db.execute("INSERT INTO auth.identities (id, user_id, provider) VALUES (%s, %s, 'email')", (uuid4(), owner))
        act_as(db, LESSON)
        (kept, version, _), (retired, _, _) = active_cards(db)
        assert rate(db, kept, version, uuid4(), "good")["scheduler_version"] == "simple-interval-v1"
        assert rate(db, retired, version, uuid4(), "easy")["scheduler_version"] == "simple-interval-v1"
        db.execute("SELECT public.activate_study_set(%s, 'flashcards', %s, %s)",
                   (LESSON, uuid4(), Jsonb(REGENERATED)))
        assert retired not in {card for card, _, _ in active_cards(db)}
        act_as(db, CONTROL)
        other, other_version, _ = active_cards(db)[0]
        assert rate(db, other, other_version, uuid4(), "hard")["scheduler_version"] == "simple-interval-v1"
        db.execute("RESET ROLE")
        db.execute("SELECT nextval(pg_get_serial_sequence('public.flashcards', 'id'))")
        db.execute("""INSERT INTO study_usage.work (owner, path, request_id, kind, expires_at, lease, completed)
                      VALUES (%s, '/process-pdf', 'dummy', 'import', 0, 'dummy', true)""", (LESSON,))
        db.execute("INSERT INTO study_usage.daily_usage VALUES ('2026-12-31', %s, 1, 1, 0, 128)", (LESSON,))
        db.execute("INSERT INTO study_usage.pdf_batch_attempts VALUES (%s, '/process-pdf', 'dummy', 0)", (LESSON,))
        db.execute("""INSERT INTO study_usage.provider_spend_reservations
                      VALUES (%s, '2026-12-31T00:00:00Z', %s, '/synthetic', 'dummy', 'synthetic', 1)""", (uuid4(), LESSON))
    snapshot = take_snapshot()
    snapshot.update(revision=Path("source-revision.txt").read_text().strip(), source="offline-review-fixture",
                    expected=read_reviews(), retired=str(retired))
    print(json.dumps(snapshot))


def restore():
    snapshot = json.loads(Path("review-backup.json").read_text())
    assert snapshot["source"] == "offline-review-fixture"
    with psycopg.connect() as db:
        restore_database(db, snapshot)
    actual = take_snapshot()
    for key in ("migrations", "counts", "tables", "sequences"):
        assert actual[key] == snapshot[key], f"Mismatch in restored {key}."
    read_meter(snapshot)
    assert read_reviews() == snapshot["expected"]
    assert snapshot["counts"]["public.flashcard_review_events"] == snapshot["counts"]["public.flashcard_review_state"] == 3

    first = snapshot["expected"][LESSON]
    assert snapshot["retired"] in {row["stable_card_id"] for row in first["history"]["review_events"]}
    assert snapshot["retired"] not in {row[0] for row in first["active"]}
    assert first["active"][0][2] is not None
    receipt = next(event for event in first["history"]["review_events"] if event["stable_card_id"] != snapshot["retired"])
    with psycopg.connect() as db:
        act_as(db, LESSON)
        original = rate(db, int(receipt["stable_card_id"]), receipt["version_id"], receipt["request_id"], receipt["rating"])
        assert original["due_at"] == receipt["due_at"]
        db.execute("SELECT public.activate_study_set(%s, 'flashcards', %s, %s)", (LESSON, uuid4(), Jsonb([
            *REGENERATED, {"front": "Which plane contains both axes?", "back": "The coordinate plane", "difficulty": "easy"},
        ])))
        new, current_version, due = active_cards(db)[-1]
        assert new > snapshot["sequences"]["public.flashcards.id"][0] and due is None
        saved = rate(db, new, current_version, uuid4(), "hard")
        assert saved["scheduler_version"] == "simple-interval-v1"
        assert len(export(db)["review_events"]) == len(first["history"]["review_events"]) + 1
    assert read_reviews()[CONTROL] == snapshot["expected"][CONTROL]
    print(json.dumps({
        "revision": snapshot["revision"], "tables_verified": len(snapshot["tables"]),
        "review_events_restored": 3, "due_dates_restored": 3, "meter_tables_verified": len(METER),
        "accounts_verified": 2, "retired_receipt_preserved": True, "retry_receipt_preserved": True,
        "new_rating_saved_after_restore": True,
    }))


if __name__ == "__main__":
    {"capture": capture, "restore": restore}[sys.argv[1]]()
