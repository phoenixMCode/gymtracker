import sqlite3

from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.workouts.training import (
    add_exercise,
    create_split,
    get_or_create_session,
    log_set,
    undo_last_set,
)


def test_migration_creates_domain_schema():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        tables = {row["name"] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        assert {"exercises", "split_templates", "sessions", "performed_sets", "goals"} <= tables


def test_exercise_split_and_resume_session():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Back squat", "kg")
        split = create_split(db, "Lower / Upper", ["Lower A", "Upper A"])
        day = db.execute("SELECT id FROM split_days WHERE split_id=? ORDER BY day_order", (split["id"],)).fetchone()
        first = get_or_create_session(db, day["id"])
        resumed = get_or_create_session(db, day["id"])
        assert first["id"] == resumed["id"]
        assert exercise["display_name"] == "Back squat"


def test_set_submission_is_retry_safe_and_undo_is_soft():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Bench press")
        session = get_or_create_session(db, None)
        with transaction(db):
            first, created = log_set(db, session["id"], exercise["id"], 8, 100, "kg", "request-123")
            retry, created_retry = log_set(db, session["id"], exercise["id"], 8, 100, "kg", "request-123")
        assert created and not created_retry
        assert first["id"] == retry["id"]
        count = db.execute("SELECT COUNT(*) FROM performed_sets").fetchone()[0]
        assert count == 1
        with transaction(db):
            assert undo_last_set(db, session["id"])
        visible = db.execute("SELECT COUNT(*) FROM performed_sets WHERE deleted_at IS NULL").fetchone()[0]
        assert visible == 0


def test_negative_set_values_are_not_inserted():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Deadlift")
        session = get_or_create_session(db, None)
        try:
            log_set(db, session["id"], exercise["id"], -1, -10, "kg", "negative")
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("negative values must violate a constraint")
