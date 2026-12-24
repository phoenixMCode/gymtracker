from fastapi.testclient import TestClient

from app import main
from app.database.connection import connect, transaction
from app.workouts.training import (
    complete_session,
    get_or_create_session,
    log_set,
    record_set_effort,
    update_session_totals,
)


def seed_workouts():
    with connect(main.settings.database_path) as db, transaction(db):
        day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()[0]
        exercise = db.execute('SELECT exercise_id FROM template_exercises WHERE split_day_id=?', (day,)).fetchone()[0]
        session = get_or_create_session(db, day)
        performed, _ = log_set(db, session['id'], exercise, 6, 100, 'lb', 'original-set')
        record_set_effort(db, performed['id'], 8, 2)
        complete_session(db, session['id'])
        update_session_totals(db, session['id'])
        newer = get_or_create_session(db, day)
        original = dict(db.execute('SELECT * FROM sessions WHERE id=?', (session['id'],)).fetchone())
    return original, dict(newer), dict(performed), exercise


def test_continue_reopens_exact_workout_and_preserves_records():
    with TestClient(main.app) as client:
        original, newer, performed, exercise = seed_workouts()
        client.get('/history')
        token = client.cookies['csrf_token']
        url = f"/sessions/{original['id']}/reopen"
        assert client.post(url, data={'csrf_token': 'bad'}).status_code == 403
        response = client.post(url, data={'csrf_token': token}, follow_redirects=False)
        location = f"/?session_id={original['id']}#log-set"
        assert response.headers['location'] == location
        html = client.get(location).text
        assert f'name="session_id" value="{original["id"]}"' in html
        with connect(main.settings.database_path) as db:
            reopened = dict(db.execute('SELECT * FROM sessions WHERE id=?', (original['id'],)).fetchone())
            assert reopened == {**original, 'status': 'in_progress', 'completed_at': None}
            assert dict(db.execute('SELECT * FROM sessions WHERE id=?', (newer['id'],)).fetchone()) == newer
            assert dict(db.execute('SELECT * FROM performed_sets WHERE id=?', (performed['id'],)).fetchone()) == performed
            assert db.execute('SELECT COUNT(*) FROM session_totals WHERE session_id=?', (original['id'],)).fetchone()[0] == 0
        # Duplicate reopen is harmless, then new sets belong to the older reopened session.
        assert client.post(url, data={'csrf_token': token}).status_code == 200
        response = client.post('/sets', data=dict(csrf_token=token,session_id=original['id'],exercise_id=exercise,reps=5,load=100,units='lb',idempotency_key='continued-set'), follow_redirects=False)
        assert response.headers['location'] == location
        client.post(f"/sessions/{original['id']}/complete", data={'csrf_token': token})
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT set_count FROM session_totals WHERE session_id=?', (original['id'],)).fetchone()[0] == 2


def test_delete_requires_confirmation_and_removes_only_target_workout():
    with TestClient(main.app) as client:
        original, newer, performed, exercise = seed_workouts()
        client.get('/history')
        token = client.cookies['csrf_token']
        url = f"/sessions/{original['id']}/delete"
        assert client.post(url, data={'csrf_token': 'bad', 'confirm_delete': 'true'}).status_code == 403
        assert client.post(url, data={'csrf_token': token}).status_code == 422
        with connect(main.settings.database_path) as db, transaction(db):
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 2
            db.execute("INSERT INTO videos(stable_id,local_path,original_name,session_id,set_id) VALUES('test-video','retained.mp4','retained.mp4',?,?)", (original['id'], performed['id']))
        assert client.post(url, data={'csrf_token':token,'confirm_delete':'true'}).status_code == 200
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1
            assert db.execute('SELECT id FROM sessions').fetchone()[0] == newer['id']
            for table in ('performed_sets','set_effort','session_totals'):
                assert db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] == 0
            video = db.execute('SELECT * FROM videos').fetchone()
            assert video['local_path'] == 'retained.mp4' and video['session_id'] is None and video['set_id'] is None
            assert not db.execute('PRAGMA foreign_key_check').fetchall()
        assert client.post(f"/sessions/{original['id']}/reopen", data={'csrf_token':token}).status_code == 404
        assert client.get(f"/?session_id={original['id']}").status_code == 404
        # Deletion also supports unfinished workouts and repeat submissions.
        for _ in range(2):
            assert client.post(f"/sessions/{newer['id']}/delete", data={'csrf_token':token,'confirm_delete':'true'}).status_code == 200
