"""Read back reviews through FastAPI, PostgREST, and PostgreSQL in the local rehearsal."""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier, Thread
from uuid import uuid4

import httpx
import psycopg
from api_check import CONTROL, LESSON, LOOPBACK, RestProxyServer
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from review_fixtures import CHECKPOINTS, REVIEWS, queue_sizes

ORIGINAL = [
    {"front": "Which axis is horizontal?", "back": "X", "difficulty": "easy"},
    {"front": "Which axis is vertical?", "back": "Y", "difficulty": "easy"},
]
EVENTS = "/flashcard_review_events"
STATE = "/flashcard_review_state"
ACTIVE = "/active_flashcard_reviews"
SUBMIT = "/flashcard-review-events"
QUEUE = "/review-queue"
HISTORY = "/review-history"
REVIEW_MUTATIONS = """FUNCTION
    public.record_flashcard_review(uuid, bigint, uuid, uuid, text),
    study_private.record_flashcard_review(uuid, bigint, uuid, uuid, text),
    public.add_quiz_review_card(uuid, uuid, bigint),
    study_private.add_quiz_review_card(uuid, uuid, bigint)"""


def seed():
    with psycopg.connect() as db:
        for owner in (LESSON, CONTROL):
            db.execute("INSERT INTO auth.users(id) VALUES (%s)", (owner,))
            db.execute("""INSERT INTO contents (owner_id, id, title, source_type, raw_text, status)
                       VALUES (%s, %s, 'Axes', 'pdf', 'Dummy', 'ready')""", (owner, LESSON))
            db.execute("SET LOCAL ROLE authenticated")
            db.execute("SELECT set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": owner}),))
            for _ in range(2):
                db.execute("SELECT public.activate_study_set(%s, 'flashcards', %s, %s)",
                           (LESSON, uuid4(), Jsonb(ORIGINAL)))
            db.execute("SELECT public.review_flashcard(%s)", (LESSON,))
            db.execute("RESET ROLE")


def compare(db):
    fsrs = json.loads(Path("fsrs-due-times.json").read_text())
    simple = []
    intervals = {}
    for (card, rating, timestamp), fsrs_at, expected in zip(
        REVIEWS, fsrs, (0, 1, 2, 4, 2, 2, 4, 5, 0, 2), strict=True
    ):
        now = datetime.fromisoformat(timestamp)
        days, due = db.execute("SELECT * FROM study_private.simple_interval_v1(%s, %s, %s)",
                               (rating, intervals.get(card, 0), now)).fetchone()
        assert days == expected
        assert due == now + (timedelta(days=expected) if expected else timedelta(minutes=10))
        simple.append(due.astimezone(UTC).isoformat())
        intervals[card] = days
        print(f"{card:10} {rating:5} {timestamp}  {simple[-1]}  {fsrs_at}")
    db.execute("SET TIME ZONE 'America/New_York'")
    start = datetime.fromisoformat("2027-03-13T17:00:00+00:00")
    assert db.execute("SELECT due_at FROM study_private.simple_interval_v1('hard', 0, %s)",
                      (start,)).fetchone()[0] == start + timedelta(hours=24)
    db.execute("SET TIME ZONE 'UTC'")
    print("Due counts (simple, FSRS):")
    for cutoff, simple_count, fsrs_count in zip(CHECKPOINTS, queue_sizes(simple), queue_sizes(fsrs), strict=True):
        print(cutoff, simple_count, fsrs_count)


def verify(client, rest, db, a, b):
    deck_path = f"/flashcards/{LESSON}"
    deck = client.get(deck_path, headers=a).raise_for_status().json()
    card, replaced = [item["stable_card_id"] for item in deck["flashcards"]]
    version = deck["version_id"]
    assert db.execute("SELECT count(DISTINCT stable_card_id), count(*) FROM flashcards WHERE owner_id = %s",
                      (LESSON,)).fetchone() == (2, 4)
    assert rest.get(EVENTS, headers=a).raise_for_status().json() == []
    assert rest.get(STATE, headers=a).raise_for_status().json() == []
    assert client.get(QUEUE).status_code == 401
    initial = client.get(QUEUE, headers=a).raise_for_status().json()
    assert initial["due_count"] == 2 and initial["next_due_at"] is None
    assert [item["stable_card_id"] for item in initial["cards"]] == [card, replaced]
    assert client.get(QUEUE, headers=a, params={"content_id": str(uuid4())}).json()["cards"] == []
    assert client.post(f"/study-progress/{LESSON}/flashcard-reviewed", headers=a).is_success
    assert rest.get(EVENTS, headers=a).raise_for_status().json() == []

    payload = {"content_id": LESSON, "stable_card_id": card, "version_id": version,
               "request_id": str(uuid4()), "rating": "good"}
    assert client.post(SUBMIT, json=payload).status_code == 401
    assert client.post(SUBMIT, headers=a, json={**payload, "rating": "pass"}).status_code == 422
    assert client.post(SUBMIT, headers=a, json={**payload, "reviewed_at": "2027-01-01"}).status_code == 422
    assert client.post(SUBMIT, headers=b, json=payload).status_code == 404

    before = db.execute("SELECT clock_timestamp()").fetchone()[0]
    barrier = Barrier(2)

    def rate():
        barrier.wait(timeout=5)
        with TestClient(client.app) as peer:
            return peer.post(SUBMIT, headers=a, json=payload).raise_for_status().json()

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.submit(rate), pool.submit(rate)
        receipt = first.result()
        assert second.result() == receipt
    reviewed_at = datetime.fromisoformat(receipt["reviewed_at"])
    assert before <= reviewed_at <= db.execute("SELECT clock_timestamp()").fetchone()[0]
    due_at = datetime.fromisoformat(receipt["due_at"])
    assert due_at == reviewed_at + timedelta(days=2)
    assert receipt["scheduler_version"] == "simple-interval-v1"
    assert client.post(SUBMIT, headers=a, json={**payload, "rating": "hard"}).status_code == 409
    event, = rest.get(EVENTS, headers=a).raise_for_status().json()
    assert event["owner_id"] == LESSON and event["interval_days"] == 2
    assert all(event[key] == value for key, value in payload.items())
    assert db.execute("SELECT count(*) FROM flashcard_review_events").fetchone()[0] == 1
    assert db.execute("SELECT interval_days, due_at FROM flashcard_review_state").fetchone() == (2, due_at)
    limited = client.get(QUEUE, headers=a, params={"content_id": LESSON}).raise_for_status().json()
    assert limited["due_count"] == 1 and limited["cards"][0]["stable_card_id"] == replaced
    assert datetime.fromisoformat(limited["next_due_at"]) == due_at
    assert all(item["stable_card_id"] not in (card, replaced) for item in client.get(QUEUE, headers=b).json()["cards"])
    print("Concurrent requests returned one receipt. PostgreSQL saved one event and one two-day schedule.")

    db.execute("UPDATE contents SET status = 'processing' WHERE owner_id = %s AND id = %s", (LESSON, LESSON))
    assert client.get(QUEUE, headers=a).raise_for_status().json()["due_count"] == 0
    assert client.post(SUBMIT, headers=a, json={**payload, "request_id": str(uuid4())}).status_code == 404
    assert rest.get(EVENTS, headers=a).raise_for_status().json() == [event]
    db.execute("UPDATE contents SET status = 'ready' WHERE owner_id = %s AND id = %s", (LESSON, LESSON))
    restored = client.get(QUEUE, headers=a).raise_for_status().json()
    assert restored["due_count"] == 1 and restored["cards"][0]["stable_card_id"] == replaced
    assert datetime.fromisoformat(restored["next_due_at"]) == due_at
    print("A lesson suspended while processing kept its history and returned to the queue with the same schedule.")

    for table in (EVENTS, STATE, ACTIVE):
        assert rest.get(table, headers=b, params={"owner_id": f"eq.{LESSON}"}).raise_for_status().json() == []
        assert rest.get(table).status_code in (401, 403)
    for table in (EVENTS, STATE):
        fields = ("owner_id", "content_id", "stable_card_id", "interval_days", "due_at")
        row = event if table == EVENTS else {field: event[field] for field in fields}
        denied = rest.post(table, headers=a, json=row)
        assert denied.status_code == 403, (table, denied.status_code, denied.text)
    other = client.get(deck_path, headers=b).raise_for_status().json()
    other_payload = {**payload, "version_id": other["version_id"],
                     "stable_card_id": other["flashcards"][0]["stable_card_id"], "rating": "easy"}
    assert client.post(SUBMIT, headers=b, json=other_payload).raise_for_status().json()["rating"] == "easy"
    own_event, = rest.get(EVENTS, headers=b).raise_for_status().json()
    assert own_event["owner_id"] == CONTROL and own_event["request_id"] == payload["request_id"]
    print("Two accounts reused a UUID on their own cards. Cross-account reads and writes were denied.")

    retry = {**payload, "request_id": str(uuid4()), "rating": "again"}
    db.execute("""CREATE FUNCTION study_private.reject_review_state() RETURNS trigger LANGUAGE plpgsql AS $$
               BEGIN RAISE EXCEPTION 'Synthetic state write failure'; END $$""")
    db.execute("""CREATE TRIGGER reject_review_state BEFORE UPDATE ON flashcard_review_state
               FOR EACH ROW EXECUTE FUNCTION study_private.reject_review_state()""")
    with TestClient(client.app, raise_server_exceptions=False) as peer:
        assert peer.post(SUBMIT, headers=a, json=retry).status_code == 500
    assert rest.get(EVENTS, headers=a).raise_for_status().json() == [event]
    assert db.execute("SELECT interval_days, due_at FROM flashcard_review_state WHERE owner_id = %s",
                      (LESSON,)).fetchone() == (2, due_at)
    db.execute("DROP TRIGGER reject_review_state ON flashcard_review_state")
    retry_receipt = client.post(SUBMIT, headers=a, json=retry).raise_for_status().json()
    retry_due = datetime.fromisoformat(retry_receipt["due_at"])
    assert retry_due - datetime.fromisoformat(retry_receipt["reviewed_at"]) == timedelta(minutes=10)
    print("A forced state write failure rolled back the event. The same request then saved a ten-minute lapse.")

    old_card = {**payload, "stable_card_id": replaced, "request_id": str(uuid4()), "rating": "hard"}
    old_receipt = client.post(SUBMIT, headers=a, json=old_card).raise_for_status().json()
    activate = rest.post("/rpc/activate_study_set", headers=a, json={
        "p_content_id": LESSON, "p_kind": "flashcards", "p_request_id": str(uuid4()),
        "p_items": [{**ORIGINAL[1], "back": "Y axis"}, ORIGINAL[0]],
    })
    new_version = activate.raise_for_status().json()
    latest = client.get(deck_path, headers=a).raise_for_status().json()
    changed, preserved = [item["stable_card_id"] for item in latest["flashcards"]]
    assert latest["version_id"] == new_version != version and preserved == card and changed != replaced
    queue = rest.get(ACTIVE, headers=a).raise_for_status().json()
    assert {row["version_id"] for row in queue} == {new_version}
    assert {row["stable_card_id"]: datetime.fromisoformat(row["due_at"]) if row["due_at"] else None
            for row in queue} == {card: retry_due, changed: None}
    history = rest.get(EVENTS, headers=a).raise_for_status().json()
    assert {row["request_id"] for row in history} == {request["request_id"] for request in (payload, retry, old_card)}
    assert {row["version_id"] for row in history} == {version}
    assert client.post(SUBMIT, headers=a, json=payload).raise_for_status().json() == receipt
    assert client.post(SUBMIT, headers=a, json=old_card).raise_for_status().json() == old_receipt
    assert client.post(SUBMIT, headers=a, json={**payload, "request_id": str(uuid4())}).status_code == 409
    assert client.post(SUBMIT, headers=a, json={**payload, "version_id": new_version, "request_id": str(uuid4())}) \
        .raise_for_status().json()["version_id"] == new_version
    print("Regeneration kept the unchanged card's schedule and three old receipts. The rated replacement left the queue.")


def verify_quiz_suggestion(client, db, a, b):
    with db.transaction():
        db.execute("SET LOCAL ROLE authenticated")
        db.execute("SELECT set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": LESSON}),))
        version = db.execute("SELECT public.activate_study_set(%s, 'quiz', %s, %s)", (LESSON, uuid4(), Jsonb([
            {"question": "Which axis measures change over time?", "options": ["X", "Y", "Both", "Neither"],
             "correct_answer": "X", "explanation": "Time goes along X."}
        ]))).fetchone()[0]
        question = db.execute("SELECT id FROM public.quizzes WHERE version_id = %s", (version,)).fetchone()[0]
    payload = {"content_id": LESSON, "version_id": str(version), "question_id": question}
    suggest = "/quiz/review-card"
    assert client.post(suggest, headers=a, json=payload).status_code == 404
    client.post("/quiz/evaluate", headers=a, json={"content_id": LESSON, "version_id": str(version),
                "request_id": str(uuid4()), "answers": {str(question): "Y"}}).raise_for_status()
    before = client.get(QUEUE, headers=a).json()["due_count"]
    assert client.post(suggest, headers=b, json=payload).status_code == 404
    assert client.post(suggest, headers=a, json=payload).raise_for_status().json() == {"status": "added"}
    assert client.post(suggest, headers=a, json=payload).raise_for_status().json() == {"status": "already_added"}
    added = client.get(QUEUE, headers=a).raise_for_status().json()
    assert added["due_count"] == before + 1
    assert [(card["front"], card["back"]) for card in added["cards"] if "change over time" in card["front"]] == [
        ("Which axis measures change over time?", "X")
    ]
    print("The scoped queue hid future and foreign cards. A missed question appeared only after one explicit add.")


def verify_history(client, rest, db, a, b):
    assert client.get(HISTORY).status_code == 401
    assert rest.post("/rpc/export_flashcard_review_history", json={}).status_code in (401, 403)
    first = client.get(HISTORY, headers=a).raise_for_status()
    assert first.headers["cache-control"] == "private, no-store"
    a_export = first.json()
    b_export = client.get(HISTORY, headers=b).raise_for_status().json()
    assert a_export["schema_version"] == b_export["schema_version"] == 1

    for owner, history, event_count in ((LESSON, a_export, 4), (CONTROL, b_export, 1)):
        events = db.execute("""SELECT stable_card_id::text, version_id::text, request_id::text, rating, due_at
            FROM flashcard_review_events WHERE owner_id = %s ORDER BY reviewed_at, request_id""", (owner,)).fetchall()
        schedules = db.execute("""SELECT stable_card_id::text, interval_days, due_at FROM flashcard_review_state
            WHERE owner_id = %s ORDER BY content_id, stable_card_id""", (owner,)).fetchall()
        assert len(events) == event_count
        assert [(item["stable_card_id"], item["version_id"], item["request_id"], item["rating"],
                 datetime.fromisoformat(item["due_at"])) for item in history["review_events"]] == events
        assert [(item["stable_card_id"], item["interval_days"], datetime.fromisoformat(item["due_at"]))
                for item in history["schedules"]] == schedules

    active = {str(row["stable_card_id"]) for row in rest.get(ACTIVE, headers=a).raise_for_status().json()}
    assert {item["stable_card_id"] for item in a_export["review_events"]} - active
    assert all("owner_id" not in item and "front" not in item and "back" not in item
               for item in a_export["review_events"] + a_export["schedules"])

    client.delete(f"/contents/{LESSON}", headers=a).raise_for_status()
    purged = client.get(HISTORY, headers=a).raise_for_status().json()
    assert purged["review_events"] == purged["schedules"] == []
    assert client.get(QUEUE, headers=a).raise_for_status().json()["due_count"] == 0
    old_request = {key: a_export["review_events"][0][key] for key in (
        "content_id", "stable_card_id", "version_id", "request_id", "rating")}
    old_request["stable_card_id"] = int(old_request["stable_card_id"])
    assert client.post(SUBMIT, headers=a, json=old_request).status_code == 404
    for table in ("flashcard_review_events", "flashcard_review_state"):
        assert db.execute(f"SELECT count(*) FROM {table} WHERE owner_id = %s", (LESSON,)).fetchone() == (0,)
    unaffected = client.get(HISTORY, headers=b).raise_for_status().json()
    assert unaffected["review_events"] == b_export["review_events"]
    assert unaffected["schedules"] == b_export["schedules"]
    print("Both accounts exported their own schedules and receipts, including retired cards. Lesson deletion purged only its owner's rows.")


def verify_pause_and_resume(client, rest, db, auth):
    before = client.get(HISTORY, headers=auth).raise_for_status().json()
    event, = before["review_events"]
    payload = {key: event[key] for key in ("content_id", "stable_card_id", "version_id", "request_id", "rating")}
    payload["stable_card_id"] = int(payload["stable_card_id"])
    old_receipt = client.post(SUBMIT, headers=auth, json=payload).raise_for_status().json()
    new_request = {**payload, "request_id": str(uuid4()), "rating": "again"}

    db.execute(f"REVOKE EXECUTE ON {REVIEW_MUTATIONS} FROM authenticated")
    try:
        denied = rest.post("/rpc/record_flashcard_review", headers=auth,
                           json={f"p_{key}": value for key, value in new_request.items()})
        assert denied.status_code == 403 and denied.json()["code"] == "42501"
        denied = rest.post("/rpc/add_quiz_review_card", headers=auth, json={
            "p_content_id": event["content_id"], "p_version_id": event["version_id"], "p_question_id": 1,
        })
        assert denied.status_code == 403 and denied.json()["code"] == "42501"
        assert client.get(f"/flashcards/{event['content_id']}", headers=auth).is_success
        assert client.post(f"/study-progress/{event['content_id']}/flashcard-reviewed", headers=auth).is_success
        paused = client.get(HISTORY, headers=auth).raise_for_status().json()
        assert (paused["review_events"], paused["schedules"]) == (before["review_events"], before["schedules"])
    finally:
        db.execute(f"GRANT EXECUTE ON {REVIEW_MUTATIONS} TO authenticated")

    assert client.post(SUBMIT, headers=auth, json=payload).raise_for_status().json() == old_receipt
    receipt = client.post(SUBMIT, headers=auth, json=new_request).raise_for_status().json()
    resumed = client.get(HISTORY, headers=auth).raise_for_status().json()
    assert len(resumed["review_events"]) == 2
    schedule, = resumed["schedules"]
    assert datetime.fromisoformat(schedule["due_at"]) == datetime.fromisoformat(receipt["due_at"])
    print("Pausing denied review writes while preserving ordinary study and export. Resuming replayed the old receipt and saved one new event.")


def run():
    from accounts import Gateway, headers

    with RestProxyServer((LOOPBACK, 0), Gateway) as proxy:
        os.environ.update(SUPABASE_URL=f"http://{LOOPBACK}:{proxy.server_port}", SUPABASE_ANON_KEY="synthetic",
                          GEMINI_API_KEY="synthetic")
        from app.main import app

        thread = Thread(target=proxy.serve_forever)
        thread.start()
        try:
            with (TestClient(app) as client, httpx.Client(base_url=f"http://{LOOPBACK}:3000", trust_env=False) as rest,
                  psycopg.connect(autocommit=True) as db):
                compare(db)
                verify(client, rest, db, headers(LESSON), headers(CONTROL))
                verify_quiz_suggestion(client, db, headers(LESSON), headers(CONTROL))
                verify_history(client, rest, db, headers(LESSON), headers(CONTROL))
                verify_pause_and_resume(client, rest, db, headers(CONTROL))
        finally:
            proxy.shutdown()
            thread.join()
    print("VERIFIED")


if __name__ == "__main__":
    {"seed": seed, "verify": run}[sys.argv[1]]()
