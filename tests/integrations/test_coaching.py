from app.integrations.coaching import rules_based_proposal
from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.workouts.training import add_exercise, get_or_create_session, log_set


def test_rules_proposal_requires_baseline_for_unknown_exercise():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        try:
            rules_based_proposal(db, 999)
        except ValueError:
            return
        raise AssertionError("unknown exercise must be rejected")


def test_rules_proposal_requires_two_comparable_sets():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Bench press")
        proposal = rules_based_proposal(db, exercise["id"])
        assert proposal.weight_delta == 0
        assert "Baseline needed" in proposal.reason


def test_rules_proposal_uses_available_increment_and_effort():
    with connect(":memory:") as db:
        migrate(db, MIGRATIONS)
        exercise = add_exercise(db, "Bench press")
        session = get_or_create_session(db, None)
        with transaction(db):
            log_set(db, session["id"], exercise["id"], 8, 80, "kg", "a")
            log_set(db, session["id"], exercise["id"], 8, 82.5, "kg", "b")
        db.execute("UPDATE performed_sets SET rpe=7")
        proposal = rules_based_proposal(db, exercise["id"])
        assert proposal.weight_delta == 2.5
