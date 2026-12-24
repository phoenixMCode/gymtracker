from contextlib import contextmanager

from fastapi.testclient import TestClient

from app import main
from app.analytics.workouts import logged_sets
from app.database.connection import connect, migrate, transaction
from app.analytics.progress import overview_summary
from app.database.schema import MIGRATIONS
from app.workouts.training import (
    add_exercise,
    get_or_create_session,
    log_set,
    recommended_set,
    record_body_weight,
)


def test_recommendation_rises_with_low_rpe():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Bench press")
        session = get_or_create_session(db, None)
        with transaction(db):
            performed_set, _ = log_set(db, session["id"], exercise["id"], 8, 80, "kg", "recommendation", "work")
            db.execute("INSERT INTO set_effort(performed_set_id,rpe) VALUES(?,7)", (performed_set["id"],))
        db.execute("UPDATE set_effort SET rpe=7")
        recommendation = recommended_set(db, exercise["id"])
        assert recommendation["load"] == 82.5
        assert recommendation["reps"] == 8


def test_body_weight_and_overview_summary():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        entry = record_body_weight(db, 82.4, "kg", "2026-11-24")
        summary = overview_summary(db)
        assert entry["weight"] == 82.4
        assert summary["body_weight"][0]["weight"] == 82.4


def test_recommendation_returns_baseline_before_history():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Deadlift")
        recommendation = recommended_set(db, exercise["id"])
        assert recommendation["load"] is None
        assert recommendation["reps"] == 8


def test_overview_reads_performed_sets_once(monkeypatch):
    statements = []
    original_connect = main.connect

    @contextmanager
    def traced_connect(target):
        with original_connect(target) as database:
            if hasattr(database, "set_trace_callback"):
                database.set_trace_callback(statements.append)
            yield database

    monkeypatch.setattr(main, "connect", traced_connect)
    with TestClient(main.app) as client:
        response = client.get("/overview")
        overview_end = len(statements)
        heavy_response = client.get("/overview/heavy")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert 'data-muscle-recency=' not in response.text
    assert 'id="overview-heavy-content"' in response.text
    assert heavy_response.status_code == 200
    assert heavy_response.headers["cache-control"] == "no-store"
    assert 'data-muscle-recency=' in heavy_response.text
    assert 'aria-label="Last 14 days summary"' in heavy_response.text
    initial_reads = [statement for statement in statements[:overview_end] if "FROM PERFORMED_SETS" in statement.upper()]
    assert len(initial_reads) == 0
    initial_plan_reads = [
        statement for statement in statements[:overview_end]
        if statement.lstrip().upper().startswith("SELECT")
        and "TEMPLATE_EXERCISES" in statement.upper()
    ]
    assert not initial_plan_reads
    heavy_statements = statements[overview_end:]
    heavy_reads = [statement for statement in heavy_statements if "FROM PERFORMED_SETS" in statement.upper()]
    assert len(heavy_reads) == 1
    heavy_plan_reads = [
        statement for statement in heavy_statements
        if statement.lstrip().upper().startswith("SELECT")
        and "TEMPLATE_EXERCISES" in statement.upper()
    ]
    assert len(heavy_plan_reads) == 2


def test_overview_summary_reuses_shared_rows_including_cancelled_sessions():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Summary test bench", "lb")
        session = get_or_create_session(db, None)
        with transaction(db):
            log_set(db, session["id"], exercise["id"], 5, 100, "lb", "summary-test")
            db.execute("UPDATE sessions SET status='cancelled' WHERE id=?", (session["id"],))

        expected = overview_summary(db)
        actual = overview_summary(db, rows=logged_sets(db, include_cancelled=True))

        assert dict(expected["recent_win"]) == actual["recent_win"]
        assert expected["estimated_1rm"] == actual["estimated_1rm"]
        assert expected["exercise_series"] == actual["exercise_series"]
