from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.workouts.training import (
    add_exercise,
    create_goal,
    get_or_create_session,
    log_set,
    record_set_effort,
    substitute_exercise,
    update_session_totals,
)


def test_rpe_rir_effort_recorded():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Bench")
        session = get_or_create_session(db, None)
        with transaction(db):
            performed_set, _ = log_set(db, session["id"], exercise["id"], 8, 80, "kg", "effort-1")
            record_set_effort(db, performed_set["id"], 8.5, 1.5)
        row = db.execute("SELECT rpe,rir FROM set_effort WHERE performed_set_id=?", (performed_set["id"],)).fetchone()
        assert (row["rpe"], row["rir"]) == (8.5, 1.5)


def test_session_totals_and_history():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Squat")
        session = get_or_create_session(db, None)
        with transaction(db):
            log_set(db, session["id"], exercise["id"], 5, 100, "kg", "volume-1")
            log_set(db, session["id"], exercise["id"], 5, 100, "kg", "volume-2")
            totals = update_session_totals(db, session["id"])
        assert totals["set_count"] == 2
        assert totals["total_reps"] == 10
        assert totals["total_volume"] == 1000


def test_goal_and_substitution():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        original = add_exercise(db, "Press")
        replacement = add_exercise(db, "Machine press")
        session = get_or_create_session(db, None)
        goal = create_goal(db, "Press 60 kg", "load", 60, "kg", original["id"], "2026-11-24", "2027-01-01")
        with transaction(db):
            substitute_exercise(db, session["id"], original["id"], replacement["id"])
        row = db.execute("SELECT substitute_exercise_id FROM exercise_substitutions WHERE session_id=?", (session["id"],)).fetchone()
        assert goal["target_value"] == 60
        assert row["substitute_exercise_id"] == replacement["id"]
