from datetime import date
from fastapi.testclient import TestClient

import app.main as main
import app.workout_calendar as workout_calendar
from app.database import connect, transaction
from app.training import add_exercise
from app.workout_calendar import move_schedule, prepare_schedule


def test_picker_does_not_start_or_resume_workouts():
    with TestClient(main.app) as client:
        for _ in range(2):
            page = client.get('/').text
            assert "What's today?" in page
            assert 'id="quick-exercise-search"' in page
            assert 'data-exercise-search' in page
            assert 'aria-controls="quick-exercise-id"' in page
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
            day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()[0]
        client.get(f'/?split_day_id={day}')
        with connect(main.settings.database_path) as db:
            before = [tuple(r) for r in db.execute('SELECT * FROM sessions')]
        response = client.get('/')
        assert "What's today?" in response.text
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
        assert "What's today?" in client.get('/').text
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1


def test_workout_landing_recommendation_tracks_calendar_moves(monkeypatch):
    today = date(2026, 12, 16)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    monkeypatch.setattr(workout_calendar, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        client.get('/')
        with connect(main.settings.database_path) as db:
            with transaction(db):
                split_id = db.execute(
                    'SELECT id FROM split_templates WHERE is_active=1 LIMIT 1'
                ).fetchone()['id']
                day = db.execute(
                    'SELECT id FROM split_days WHERE split_id=? AND day_name LIKE ?',
                    (split_id, 'Shoulders%'),
                ).fetchone()
                if not day:
                    order = db.execute(
                        'SELECT COALESCE(MAX(day_order),0)+1 FROM split_days WHERE split_id=?',
                        (split_id,),
                    ).fetchone()[0]
                    db.execute(
                        'INSERT INTO split_days(split_id,day_name,day_order) VALUES(?,?,?)',
                        (split_id, 'Shoulders & Arms', order),
                    )
                prepare_schedule(db, split_id, today)
                move_schedule(
                    db, split_id, mode='all', target_date=today.isoformat(), today=today,
                )

        page = client.get('/')
        assert '<h2 id="today-plan-heading">Shoulders &amp; Arms</h2>' in page.text
        assert "Start today's workout" in page.text
        assert 'href="/calendar"' in page.text

        with connect(main.settings.database_path) as db, transaction(db):
            split_id = db.execute(
                'SELECT id FROM split_templates WHERE is_active=1 LIMIT 1'
            ).fetchone()['id']
            move_schedule(
                db, split_id, mode='all', target_date='2026-12-17', today=today,
            )
        page = client.get('/')
        assert '<h2 id="today-plan-heading">Rest day</h2>' in page.text
        assert 'Next up: <strong>Shoulders &amp; Arms</strong> · 2026-12-17' in page.text


def test_invalid_day_does_not_create_workout():
    with TestClient(main.app) as client:
        assert client.get('/?split_day_id=999999').status_code == 404
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0


def test_quick_set_saves_a_completed_one_set_entry_without_opening_workout():
    with TestClient(main.app) as client:
        client.get('/')
        with connect(main.settings.database_path) as db:
            exercise = add_exercise(db, 'Quick set test')
        data = {
            'csrf_token': client.cookies['csrf_token'],
            'exercise_id': exercise['id'],
            'reps': 5,
            'load': 45,
            'units': 'kg',
            'set_kind': 'work',
            'idempotency_key': 'quick-set-test-key',
        }
        response = client.post('/sets/quick', data=data, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers['location'] == '/?set_logged=1'

        with connect(main.settings.database_path) as db:
            session = db.execute('SELECT * FROM sessions').fetchone()
            performed_set = db.execute('SELECT * FROM performed_sets').fetchone()
            assert session['name'] == 'Quick set: Quick set test'
            assert session['split_day_id'] is None
            assert session['status'] == 'completed'
            assert performed_set['session_id'] == session['id']
            assert performed_set['reps'] == 5
            assert performed_set['load'] == 45
            assert db.execute('SELECT COUNT(*) FROM session_totals').fetchone()[0] == 1

        assert client.post('/sets/quick', data=data, follow_redirects=False).status_code == 303
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1
            assert db.execute('SELECT COUNT(*) FROM performed_sets').fetchone()[0] == 1
        assert 'Set saved to History' in client.get('/?set_logged=1').text


def test_empty_workout_starts_a_fresh_unassigned_session():
    with TestClient(main.app) as client:
        client.get('/')
        with connect(main.settings.database_path) as db:
            exercise = add_exercise(db, 'Empty workout exercise')
        response = client.post(
            '/workouts/empty',
            data={'csrf_token': client.cookies['csrf_token']},
            follow_redirects=False,
        )
        assert response.status_code == 303
        session_id = response.headers['location'].split('session_id=')[1].split('#')[0]
        with connect(main.settings.database_path) as db:
            session = db.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
            assert session['name'] == 'Empty workout'
            assert session['split_day_id'] is None
            assert session['status'] == 'in_progress'
            assert db.execute('SELECT COUNT(*) FROM performed_sets WHERE session_id=?', (session_id,)).fetchone()[0] == 0
        page = client.get(response.headers['location'])
        assert page.status_code == 200
        assert 'Empty workout' in page.text
        assert 'Empty workout exercise' in page.text
        assert f'/?session_id={session_id}#log-set' in client.get('/').text

        quick_set = client.post(
            '/sets/quick',
            data={
                'csrf_token': client.cookies['csrf_token'],
                'exercise_id': exercise['id'],
                'reps': 3,
                'load': 20,
                'units': 'kg',
                'idempotency_key': 'quick-set-alongside-empty-workout',
            },
            follow_redirects=False,
        )
        assert quick_set.status_code == 303
        with connect(main.settings.database_path) as db:
            sessions = db.execute('SELECT name,status FROM sessions ORDER BY id').fetchall()
            assert [(row['name'], row['status']) for row in sessions] == [
                ('Empty workout', 'in_progress'),
                ('Quick set: Empty workout exercise', 'completed'),
            ]
