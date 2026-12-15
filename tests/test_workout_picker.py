from fastapi.testclient import TestClient

import app.main as main
from app.database import connect


def test_picker_does_not_start_or_resume_workouts():
    with TestClient(main.app) as client:
        for _ in range(2):
            assert 'Choose your workout' in client.get('/').text
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
            day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()[0]
        client.get(f'/?split_day_id={day}')
        with connect(main.settings.database_path) as db:
            before = [tuple(r) for r in db.execute('SELECT * FROM sessions')]
        response = client.get('/')
        assert 'Choose your workout' in response.text
        assert 'id="log-set"' not in response.text
        assert 'Resume workout' not in response.text  # Empty auto-created sessions are not advertised as active.
        with connect(main.settings.database_path) as db:
            assert before == [tuple(r) for r in db.execute('SELECT * FROM sessions')]


def test_selected_day_persists_through_logging_and_undo():
    with TestClient(main.app) as client:
        client.get('/')
        with connect(main.settings.database_path) as db:
            day = db.execute('SELECT * FROM split_days ORDER BY day_order LIMIT 1 OFFSET 1').fetchone()
            exercise = db.execute('SELECT exercise_id FROM template_exercises WHERE split_day_id=? ORDER BY exercise_order', (day['id'],)).fetchone()[0]
        selected_url = f"/?split_day_id={day['id']}"
        assert day['day_name'] in client.get(selected_url).text
        with connect(main.settings.database_path) as db:
            session = db.execute('SELECT * FROM sessions').fetchone()
            assert session['split_day_id'] == day['id']
        data = dict(csrf_token=client.cookies['csrf_token'], session_id=session['id'], exercise_id=exercise,
                    reps=5, load=50, units='lb', idempotency_key='picker-test')
        response = client.post('/sets', data=data, follow_redirects=False)
        assert response.headers['location'] == f"/?session_id={session['id']}#log-set"
        assert 'Resume workout' in client.get('/').text
        client.get(selected_url)
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1
            assert db.execute('SELECT session_id FROM performed_sets').fetchone()[0] == session['id']
        response = client.post('/sets/undo', data=dict(csrf_token=client.cookies['csrf_token'], session_id=session['id']), follow_redirects=False)
        assert response.headers['location'] == f"/?session_id={session['id']}#log-set"
        client.post(f"/sessions/{session['id']}/complete", data=dict(csrf_token=client.cookies['csrf_token']))
        assert 'Choose your workout' in client.get('/').text
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1


def test_invalid_day_does_not_create_workout():
    with TestClient(main.app) as client:
        assert client.get('/?split_day_id=999999').status_code == 404
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
