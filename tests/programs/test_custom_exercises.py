from fastapi.testclient import TestClient

from app import main
from app.database.connection import connect, transaction
from app.programs.muscles import muscle_map
from app.workouts.training import create_split


def setup_client():
    with connect(main.settings.database_path) as db, transaction(db):
        create_split(db, "My split", ["Upper 1", "Lower 1"])
        day = db.execute("SELECT id FROM split_days ORDER BY id").fetchone()["id"]
    c = TestClient(main.app)
    page = c.get("/program")
    assert "Create exercise for Upper 1" in page.text
    return c, day


def test_create_custom_exercise_assigns_once_and_retains_tags():
    c, day = setup_client()
    form = dict(csrf_token=c.cookies["csrf_token"], name=" Cable   lateral raise ",
                primary_group="Side delts", focus="Lateral deltoid", equipment="Cable")
    url = f"/program/days/{day}/custom-exercise"
    first = c.post(url, data=form, follow_redirects=False)
    assert first.status_code == 303
    assert "exercise_notice=added" in first.headers["location"]
    assert "Cable lateral raise" in c.get(first.headers["location"]).text
    second = c.post(url, data={**form, "name": "cable lateral RAISE"}, follow_redirects=False)
    assert "exercise_notice=duplicate" in second.headers["location"]
    with connect(main.settings.database_path) as db:
        exercise = db.execute("SELECT * FROM exercises").fetchone()
        assert exercise["equipment"] == "Cable"
        assert muscle_map(db)[exercise["id"]] == {"group": ["Side delts"], "focus": ["Lateral deltoid"]}
        row = db.execute("SELECT * FROM template_exercises").fetchone()
        assert (row["split_day_id"], row["target_sets"], row["target_reps_min"], row["target_reps_max"]) == (day, 3, 6, 10)
        assert db.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM template_exercises").fetchone()[0] == 1


def test_invalid_targets_and_unknown_day_leave_no_exercise():
    c, day = setup_client()
    form = dict(csrf_token=c.cookies["csrf_token"], name="Custom squat", primary_group="Quadriceps")
    invalid = c.post(f"/program/days/{day}/custom-exercise",
                     data={**form, "target_reps_max": 2}, follow_redirects=False)
    missing = c.post("/program/days/99999/custom-exercise", data=form, follow_redirects=False)
    assert "exercise_notice=invalid" in invalid.headers["location"]
    assert "exercise_notice=day" in missing.headers["location"]
    with connect(main.settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] == 0


def test_group_only_succeeds_without_inventing_specific_muscles():
    c, day = setup_client()
    result = c.post(f"/program/days/{day}/custom-exercise", data={
        "csrf_token": c.cookies["csrf_token"], "name": "Custom row", "primary_group": "Lats",
    }, follow_redirects=False)
    assert "exercise_notice=added" in result.headers["location"]
    with connect(main.settings.database_path) as db:
        eid = db.execute("SELECT id FROM exercises").fetchone()["id"]
        assert muscle_map(db)[eid] == {"group": ["Lats"], "focus": []}
