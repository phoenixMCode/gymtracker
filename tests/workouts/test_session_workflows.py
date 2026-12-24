from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.workouts.training import (
    add_exercise,
    assign_template_exercise,
    complete_session,
    create_split,
    edit_last_set,
    get_or_create_session,
    log_set,
)


def test_complete_session_and_edit_last_set():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Press")
        session = get_or_create_session(db, None)
        with transaction(db):
            log_set(db, session["id"], exercise["id"], 8, 50, "kg", "edit-1")
            assert edit_last_set(db, session["id"], 10, 52.5, "kg")
            assert complete_session(db, session["id"])
        saved = db.execute("SELECT reps,load,units FROM performed_sets WHERE session_id=?", (session["id"],)).fetchone()
        finished = db.execute("SELECT status,completed_at FROM sessions WHERE id=?", (session["id"],)).fetchone()
        assert (saved["reps"], saved["load"], saved["units"]) == (10, 52.5, "kg")
        assert finished["status"] == "completed" and finished["completed_at"]


def test_assign_template_exercise():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Row")
        split = create_split(db, "Back", ["Pull"])
        day = db.execute("SELECT id FROM split_days WHERE split_id=?", (split["id"],)).fetchone()
        template = assign_template_exercise(db, day["id"], exercise["id"], 4, 6, 10)
        assert template["target_sets"] == 4
        assert template["target_reps_min"] == 6
        assert template["target_reps_max"] == 10
