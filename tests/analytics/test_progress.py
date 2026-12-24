from app.analytics.workouts import logged_sets
from app.database.connection import connect, migrate, transaction
from app.analytics.progress import exercise_history
from app.database.schema import MIGRATIONS
from app.workouts.training import add_exercise, get_or_create_session, log_set


def test_progress_separates_single_pr_estimate_and_source():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Back squat")
        session = get_or_create_session(db, None)
        with transaction(db):
            ten_rep_set, _ = log_set(db, session["id"], exercise["id"], 10, 100, "kg", "ten")
            single_set, _ = log_set(db, session["id"], exercise["id"], 1, 140, "kg", "single")
        history = exercise_history(db)
        item = history[0]
        assert item["heaviest"]["load"] == 140
        assert item["estimate"] is not None
        assert item["estimate"]["set_id"] == ten_rep_set["id"]
        assert item["actual_single"]["id"] == single_set["id"]


def test_progress_omits_exercise_without_work_sets():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        add_exercise(db, "Unused exercise")
        assert exercise_history(db) == []


def test_exercise_history_batches_set_reads():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        statements = []
        db.raw.set_trace_callback(statements.append) if hasattr(db, "raw") else db.set_trace_callback(statements.append)
        exercise_history(db)
        statements = [statement for statement in statements if statement.strip().upper().startswith("SELECT")]
        assert len(statements) == 2


def test_exercise_history_reuses_shared_rows_including_cancelled_sessions():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Cancelled workout history")
        session = get_or_create_session(db, None)
        with transaction(db):
            log_set(db, session["id"], exercise["id"], 5, 80, "kg", "cancelled-history")
            db.execute("UPDATE sessions SET status='cancelled' WHERE id=?", (session["id"],))

        rows = logged_sets(db, include_cancelled=True)
        assert logged_sets(db) == []
        assert exercise_history(db, rows=rows) == exercise_history(db)
