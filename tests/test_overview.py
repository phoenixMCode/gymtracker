from app.database import connect, migrate, transaction
from app.progress import overview_summary
from app.schema import MIGRATIONS
from app.training import add_exercise, get_or_create_session, log_set, recommended_set, record_body_weight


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
