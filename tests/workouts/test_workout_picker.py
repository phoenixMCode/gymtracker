from datetime import date, timedelta
from html import escape
from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.workouts import calendar as workout_calendar
from app.database.connection import connect, transaction
from app.workouts.training import add_exercise, complete_session, create_session, log_set
from app.workouts.calendar import move_schedule, prepare_schedule


def test_picker_does_not_start_or_resume_workouts():
    with TestClient(main.app) as client:
        for _ in range(2):
            page = client.get('/workout').text
            assert "<h1>Today's plan</h1>" in page
            assert 'workout-header-chip' in page
            assert 'What&#39;s today?' not in page
            assert 'id="quick-exercise-search"' in page
            assert 'data-exercise-search' in page
            assert 'aria-controls="quick-exercise-id"' in page
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
            day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()[0]
        selected = client.get(f'/?split_day_id={day}')
        assert selected.status_code == 200
        assert selected.status_code == 200
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
        response = client.get('/workout')
        assert "<h1>Today's plan</h1>" in response.text
        assert 'id="log-set"' not in response.text
        assert 'Resume workout' not in response.text
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0


def test_selected_day_persists_through_logging_and_undo():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db:
            day = db.execute('SELECT * FROM split_days ORDER BY day_order LIMIT 1 OFFSET 1').fetchone()
            exercise = db.execute('SELECT exercise_id FROM template_exercises WHERE split_day_id=? ORDER BY exercise_order', (day['id'],)).fetchone()[0]
        selected_url = f"/?split_day_id={day['id']}"
        assert client.get(selected_url).status_code == 200
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
        response = client.post(
            '/workouts/start',
            data={'csrf_token': client.cookies['csrf_token'], 'split_day_id': day['id']},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert response.headers['location'].startswith('/?session_id=')
        with connect(main.settings.database_path) as db:
            session = db.execute('SELECT * FROM sessions').fetchone()
            assert session['split_day_id'] == day['id']
        data = dict(csrf_token=client.cookies['csrf_token'], session_id=session['id'], exercise_id=exercise,
                    reps=5, load=50, units='lb', idempotency_key='picker-test')
        response = client.post('/sets', data=data, follow_redirects=False)
        assert response.headers['location'] == f"/?session_id={session['id']}#log-set"
        assert client.get('/workout').text.count('class="resume-workout-action">Resume workout</span>') == 1
        client.get(selected_url)
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1
            assert db.execute('SELECT session_id FROM performed_sets').fetchone()[0] == session['id']
        response = client.post('/sets/undo', data=dict(csrf_token=client.cookies['csrf_token'], session_id=session['id']), follow_redirects=False)
        assert response.headers['location'] == f"/?session_id={session['id']}#log-set"
        client.post(f"/sessions/{session['id']}/complete", data=dict(csrf_token=client.cookies['csrf_token']))
        assert "<h1>Today's plan</h1>" in client.get('/workout').text
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1


def test_start_requires_csrf_and_reuses_the_active_day_session():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db:
            day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()['id']
        data = {'csrf_token': client.cookies['csrf_token'], 'split_day_id': day}
        assert client.post('/workouts/start', data={**data, 'csrf_token': 'bad'}).status_code == 403
        first = client.post('/workouts/start', data=data, follow_redirects=False)
        assert first.status_code == 303
        first_location = first.headers['location']
        first_session_id = int(first_location.split('session_id=')[1].split('#')[0])
        active_page = client.get(first_location)
        assert active_page.status_code == 200
        assert 'class="resume-workout-bar"' in active_page.text
        picker = client.get('/workout')
        assert 'class="resume-workout-bar"' in picker.text
        assert f'href="{first_location}"' in picker.text
        with connect(main.settings.database_path) as db:
            started_at = db.execute('SELECT started_at FROM sessions WHERE id=?', (first_session_id,)).fetchone()[0]

        client.get(f'/?split_day_id={day}')
        second = client.post('/workouts/start', data=data, follow_redirects=False)
        assert second.headers['location'] == first_location
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 1
            assert db.execute('SELECT started_at FROM sessions WHERE id=?', (first_session_id,)).fetchone()[0] == started_at


def test_async_set_save_reconciles_retries_and_rejects_key_reuse():
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db:
            day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()[0]
            exercise = db.execute(
                'SELECT exercise_id FROM template_exercises WHERE split_day_id=? ORDER BY exercise_order LIMIT 1',
                (day,),
            ).fetchone()[0]
        start = client.post(
            '/workouts/start',
            data={'csrf_token': token, 'split_day_id': day},
            follow_redirects=False,
        )
        session_id = int(start.headers['location'].split('session_id=')[1].split('#')[0])
        active_page = client.get(start.headers['location'])
        assert active_page.status_code == 200
        assert 'data-set-management hidden' in active_page.text
        assert 'data-edit-form' in active_page.text
        assert 'data-undo-form' in active_page.text
        payload = {
            'csrf_token': token,
            'session_id': session_id,
            'exercise_id': exercise,
            'reps': 5,
            'load': 50,
            'units': 'lb',
            'set_kind': 'work',
            'idempotency_key': 'async-save-retry',
        }
        headers = {'accept': 'application/json'}
        saved = client.post('/sets', data=payload, headers=headers)
        assert saved.status_code == 201
        saved_set_id = saved.json()['set']['id']
        retry = client.post('/sets', data=payload, headers=headers)
        assert retry.status_code == 200
        assert retry.json()['created'] is False
        assert retry.json()['set']['id'] == saved_set_id
        changed_payload = {**payload, 'reps': 6}
        assert client.post('/sets', data=changed_payload, headers=headers).status_code == 409
        invalid_payload = {**payload, 'idempotency_key': 'invalid-units', 'units': 'stone'}
        assert client.post('/sets', data=invalid_payload, headers=headers).status_code == 422
        assert client.post('/sets', data={**payload, 'csrf_token': 'bad'}, headers=headers).status_code == 403
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM performed_sets WHERE session_id=?', (session_id,)).fetchone()[0] == 1

        # A key is scoped to its workout, and undo must not let a retry recreate a set.
        other = client.post('/workouts/empty', data={'csrf_token': token}, follow_redirects=False)
        other_id = int(other.headers['location'].split('session_id=')[1].split('#')[0])
        other_save = client.post('/sets', data={**payload, 'session_id': other_id}, headers=headers)
        assert other_save.status_code == 201
        assert other_save.json()['set']['id'] != saved_set_id
        client.post('/sets/undo', data={'csrf_token': token, 'session_id': session_id})
        assert client.post('/sets', data=payload, headers=headers).status_code == 409
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM performed_sets WHERE session_id=?', (session_id,)).fetchone()[0] == 1
            assert db.execute('SELECT deleted_at FROM performed_sets WHERE id=?', (saved_set_id,)).fetchone()[0]


def test_active_set_edit_checks_csrf_units_and_preserves_timestamp():
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db:
            day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()[0]
            exercise = db.execute(
                'SELECT exercise_id FROM template_exercises WHERE split_day_id=? ORDER BY exercise_order LIMIT 1',
                (day,),
            ).fetchone()[0]
        start = client.post(
            '/workouts/start',
            data={'csrf_token': token, 'split_day_id': day},
            follow_redirects=False,
        )
        session_id = int(start.headers['location'].split('session_id=')[1].split('#')[0])
        client.post('/sets', data={
            'csrf_token': token, 'session_id': session_id, 'exercise_id': exercise,
            'reps': 5, 'load': 40, 'units': 'kg', 'idempotency_key': 'edit-route-test',
        })
        with connect(main.settings.database_path) as db:
            original = db.execute(
                'SELECT id,completed_at FROM performed_sets WHERE session_id=?',
                (session_id,),
            ).fetchone()
        payload = {'csrf_token': token, 'session_id': session_id, 'reps': 7, 'load': 42.5, 'units': 'lb'}
        assert client.post('/sets/edit', data={**payload, 'csrf_token': 'bad'}).status_code == 403
        assert client.post('/sets/edit', data={**payload, 'units': 'stone'}).status_code == 422
        assert client.post('/sets/edit', data={**payload, 'load': -1}).status_code == 422
        edited = client.post('/sets/edit', data=payload, follow_redirects=False)
        assert edited.status_code == 303
        assert edited.headers['location'] == f'/?session_id={session_id}#log-set'
        with connect(main.settings.database_path) as db:
            saved = db.execute(
                'SELECT id,reps,load,units,completed_at FROM performed_sets WHERE session_id=?',
                (session_id,),
            ).fetchone()
            assert (saved['id'], saved['reps'], saved['load'], saved['units']) == (
                original['id'], 7, 42.5, 'lb',
            )
            assert saved['completed_at'] == original['completed_at']
        client.post(f'/sessions/{session_id}/complete', data={'csrf_token': token})
        assert client.post('/sets/edit', data=payload).status_code == 404


def test_workout_landing_recommendation_tracks_calendar_moves(monkeypatch):
    today = date(2026, 12, 16)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    monkeypatch.setattr(workout_calendar, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        client.get('/workout')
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

        with connect(main.settings.database_path) as db:
            moved_day = db.execute(
                'SELECT d.day_name FROM training_calendar_entries e JOIN split_days d ON d.id=e.split_day_id '
                'WHERE e.split_id=? ORDER BY e.position LIMIT 1', (split_id,),
            ).fetchone()['day_name']
        page = client.get('/workout')
        assert f'<h2 id="today-plan-heading">{escape(moved_day)}</h2>' in page.text
        assert "Start workout" in page.text
        assert 'action="/workouts/start"' in page.text
        assert 'Open calendar' not in page.text

        with connect(main.settings.database_path) as db, transaction(db):
            split_id = db.execute(
                'SELECT id FROM split_templates WHERE is_active=1 LIMIT 1'
            ).fetchone()['id']
            move_schedule(
                db, split_id, mode='all', target_date='2026-12-17', today=today,
            )
        page = client.get('/workout')
        assert '<h2 id="today-plan-heading">Rest day</h2>' in page.text
        with connect(main.settings.database_path) as db:
            next_day = db.execute(
                'SELECT d.day_name FROM training_calendar_entries e JOIN split_days d ON d.id=e.split_day_id '
                'WHERE e.split_id=? ORDER BY e.position LIMIT 1', (split_id,),
            ).fetchone()['day_name']
        assert f'Next up: <strong>{escape(next_day)}</strong>' in page.text
        assert '<time datetime="2026-12-17">Tomorrow</time>' in page.text


def test_invalid_day_does_not_create_workout():
    with TestClient(main.app) as client:
        assert client.get('/?split_day_id=999999').status_code == 404
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0


def test_quick_set_saves_a_completed_one_set_entry_without_opening_workout():
    with TestClient(main.app) as client:
        client.get('/workout')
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
        client.get('/workout')
        with connect(main.settings.database_path) as db:
            exercise = add_exercise(db, 'Empty workout exercise')
        response = client.post(
            '/workouts/empty',
            data={'csrf_token': client.cookies['csrf_token']},
            follow_redirects=False,
        )
        assert response.status_code == 303
        session_id = response.headers['location'].split('session_id=')[1].split('#')[0]
        repeated = client.post('/workouts/empty', data={'csrf_token': client.cookies['csrf_token']}, follow_redirects=False)
        assert repeated.headers['location'] == response.headers['location']
        with connect(main.settings.database_path) as db:
            session = db.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
            assert session['name'] == 'Empty workout'
            assert session['split_day_id'] is None
            assert session['status'] == 'in_progress'
            assert db.execute('SELECT COUNT(*) FROM performed_sets WHERE session_id=?', (session_id,)).fetchone()[0] == 0
        page = client.get(response.headers['location'])
        assert page.status_code == 200
        assert 'Unplanned workout' in page.text
        assert 'No exercises yet' in page.text
        assert 'data-exercise-name="Empty workout exercise"' not in page.text
        assert f'/?session_id={session_id}#log-set' in client.get('/workout').text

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



def test_workout_picker_shows_one_resume_for_planned_and_unplanned_sessions():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db:
            day = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()['id']
        started = client.post('/workouts/start', data={
            'csrf_token': client.cookies['csrf_token'], 'split_day_id': day,
        }, follow_redirects=False)
        picker = client.get('/workout').text
        assert 'class="card workout-active-card"' not in picker
        assert picker.count('class="resume-workout-action">Resume workout</span>') == 1
        assert 'class="resume-workout-bar"' in picker
        assert 'Today&#39;s plan' in picker or "Today's plan" in picker
        assert 'data-elapsed-timer' in picker
        assert 'class="workout-header-chip" data-elapsed-timer' in picker
        assert 'aria-live="off"' in picker
        active_url = started.headers['location']
        active = client.get(active_url).text
        assert active.count('data-elapsed-timer') == 1
        assert 'class="resume-workout-bar"' in active
        client.post(f"/sessions/{active_url.split('session_id=')[1].split('#')[0]}/complete",
                    data={'csrf_token': client.cookies['csrf_token']})

    with TestClient(main.app) as client:
        client.get('/workout')
        client.post('/workouts/empty', data={'csrf_token': client.cookies['csrf_token']}, follow_redirects=False)
        picker = client.get('/workout').text
        assert 'Unplanned workout' in picker
        assert picker.count('class="resume-workout-action">Resume workout</span>') == 1
        assert 'data-elapsed-timer' in picker
        assert 'Start empty workout</button>' not in picker


def test_workout_picker_rest_day_and_scheduled_day_actions(monkeypatch):
    today = date(2026, 12, 17)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    monkeypatch.setattr(workout_calendar, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db, transaction(db):
            split = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
            if not db.execute('SELECT 1 FROM split_days WHERE split_id=? AND lower(day_name) LIKE ?', (split, '%shoulders%')).fetchone():
                order = db.execute('SELECT COALESCE(MAX(day_order),0)+1 FROM split_days WHERE split_id=?', (split,)).fetchone()[0]
                db.execute('INSERT INTO split_days(split_id,day_name,day_order) VALUES(?,?,?)', (split, 'Shoulders & Arms', order))
            prepare_schedule(db, split, today)
            db.execute('UPDATE training_calendar_entries SET planned_date=?', ('2026-12-18',))
            exercise = add_exercise(db, 'Yesterday bench press')
            session = create_session(db, name='Push day')
            db.execute('UPDATE sessions SET workout_date=? WHERE id=?', ('2026-12-16', session['id']))
            log_set(db, session['id'], exercise['id'], 8, 135, 'lb', 'yesterday-summary-set')
            complete_session(db, session['id'])
        rest = client.get('/workout').text
        assert '<h2 id="today-plan-heading">Rest day</h2>' in rest
        assert 'Next up:' in rest and 'Tomorrow' in rest
        assert rest.count('Start empty workout</button>') == 1
        assert 'Yesterday\'s workout summary' in rest
        assert 'Push day' in rest and 'Yesterday bench press' in rest
        assert '1 exercise &middot; 1 set' in rest
        assert 'workout-rest-action' in rest
        with connect(main.settings.database_path) as db, transaction(db):
            db.execute('UPDATE training_calendar_entries SET planned_date=? WHERE position=(SELECT MIN(position) FROM training_calendar_entries)', (today.isoformat(),))
        scheduled = client.get('/workout').text
        assert 'Start workout</button>' in scheduled
        assert scheduled.count('Resume workout') == 0
        assert scheduled.count('Start empty workout</button>') == 1

        with connect(main.settings.database_path) as db, transaction(db):
            day_id = db.execute(
                'SELECT split_day_id FROM training_calendar_entries WHERE planned_date=?',
                (today.isoformat(),),
            ).fetchone()['split_day_id']
            completed_today = create_session(db, day_id)
            db.execute('UPDATE sessions SET workout_date=? WHERE id=?', (today.isoformat(), completed_today['id']))
            complete_session(db, completed_today['id'])
        completed_page = client.get('/workout').text
        assert "Today's workout is complete." in completed_page
        assert 'Start workout</button>' not in completed_page


def test_cardio_logs_and_weekly_progress(monkeypatch):
    today = date(2026, 12, 17)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        page = client.get('/workout')
        assert '0 / 140 min' in page.text
        assert 'Add cardio' in page.text
        assert 'Aim for 20 minutes a day' in page.text
        assert '20 min to go today' in page.text
        assert "Today's cardio goal" in page.text
        assert 'aria-valuemax="20" aria-valuenow="0"' in page.text
        assert 'aria-label="Log cardio today"' in page.text
        response = client.post('/cardio', data={
            'csrf_token': client.cookies['csrf_token'],
            'minutes': 20,
            'cardio_date': today.isoformat(),
            'activity': 'Walk',
        }, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers['location'] == '/workout#cardio-tracker'
        updated = client.get('/workout').text
        assert '20 / 140 min' in updated
        assert 'Daily goal reached' in updated
        assert 'aria-valuemax="20" aria-valuenow="20"' in updated
        assert 'Extra minutes still count.' in updated
        assert 'aria-label="Log cardio today"' not in updated
        assert '20 min · Walk' in updated
        assert 'aria-label="Cardio minutes by day this week:' in updated
        assert '2026-12-17 20 minutes' in updated
        assert '2026-12-18 0 minutes' in updated
        client.post('/cardio', data={
            'csrf_token': client.cookies['csrf_token'], 'minutes': 15,
            'cardio_date': today.isoformat(), 'activity': 'Bike',
        })
        summed = client.get('/workout').text
        assert '2026-12-17 35 minutes' in summed
        assert '35 / 140 min this week' in summed
        assert 'aria-valuemax="20" aria-valuenow="20"' in summed
        monkeypatch.setattr(main, 'local_today', lambda: today + timedelta(days=1))
        next_day = client.get('/workout').text
        assert '20 min to go today' in next_day
        assert '35 / 140 min this week' in next_day
        monkeypatch.setattr(main, 'local_today', lambda: today)
        response = client.post('/cardio', data={
            'csrf_token': client.cookies['csrf_token'],
            'minutes': 20,
            'cardio_date': (today + timedelta(days=1)).isoformat(),
            'activity': '',
        }, follow_redirects=False)
        assert response.status_code == 422


def test_cardio_chart_uses_full_card_width_and_compact_day_numbers():
    root = Path(__file__).resolve().parents[2]
    css = (root / 'app' / 'static' / 'app.css').read_text(encoding='utf-8')
    template = (root / 'app' / 'templates' / 'workouts/workout_picker.html').read_text(encoding='utf-8')
    assert '.cardio-week-chart { grid-column:1/-1; width:100%; min-width:0; grid-template-columns:repeat(7,minmax(0,1fr)); }' in css
    assert '<small aria-hidden="true">{{ day.date[8:] }}</small>' in template
    assert 'aria-label="Cardio minutes by day this week:' in template
    assert '.cardio-entry-edit label { display:grid; gap:.2rem;' in css
    assert '@media(max-width:480px) { .cardio-entry-edit { grid-template-columns:minmax(0,.72fr) minmax(0,1.28fr); }' in css


def test_cardio_sessions_are_collapsed_editable_and_removable(monkeypatch):
    today = date(2026, 12, 17)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        logged = client.post('/cardio', data={
            'csrf_token': token, 'minutes': 25, 'cardio_date': today.isoformat(), 'activity': 'Walk',
        }, follow_redirects=False)
        assert logged.status_code == 303
        page = client.get('/workout').text
        assert '<details class="cardio-entry-manager" data-cardio-entry-manager>' in page
        assert 'Log / manage cardio <span>(1)</span>' in page
        assert 'data-cardio-edit-toggle aria-pressed="false">Edit sessions' in page
        assert 'class="cardio-entry-edit" data-cardio-edit hidden' in page
        assert 'action="/cardio/' in page and '/edit"' in page
        assert 'formaction="/cardio/' in page and '/delete" formmethod="post" data-cardio-delete-button' in page

        with connect(main.settings.database_path) as db:
            entry_id = db.execute('SELECT id FROM cardio_entries').fetchone()['id']
        assert client.post(f'/cardio/{entry_id}/edit', data={
            'csrf_token': token, 'minutes': 35, 'cardio_date': today.isoformat(), 'activity': 'Bike',
        }, follow_redirects=False).status_code == 303
        updated = client.get('/workout').text
        assert '35 min · Bike' in updated
        assert '35 / 140 min' in updated
        assert client.post(f'/cardio/{entry_id}/edit', data={
            'csrf_token': token, 'minutes': 0, 'cardio_date': today.isoformat(), 'activity': 'Bike',
        }).status_code == 422
        assert client.post(f'/cardio/{entry_id}/delete', data={'csrf_token': 'bad'}).status_code == 403
        assert client.post(f'/cardio/{entry_id}/delete', data={'csrf_token': token}, follow_redirects=False).status_code == 303
        empty = client.get('/workout').text
        assert 'Log / manage cardio <span>(0)</span>' in empty
        assert 'data-cardio-edit-toggle' not in empty
        assert 'action="/cardio"' in empty


def test_empty_split_day_never_loads_the_whole_library():
    from app.workouts.training import create_split, assign_template_exercise
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db, transaction(db):
            split = create_split(db, 'Example split', ['Empty day', 'Configured day'])
            days = db.execute('SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],)).fetchall()
            empty_day, other_day = [row['id'] for row in days]
            first = add_exercise(db, 'Added only today')
            unrelated = add_exercise(db, 'Assigned to other day')
            assign_template_exercise(db, other_day, unrelated['id'], 3, 8, 12)
        token = client.cookies['csrf_token']
        start = client.post('/workouts/start', data={'csrf_token': token, 'split_day_id': empty_day}, follow_redirects=False)
        assert start.status_code == 303
        url = start.headers['location']
        session_id = int(url.split('session_id=')[1].split('#')[0])
        page = client.get(url)
        assert page.status_code == 200
        assert 'No exercises yet' in page.text
        assert 'Edit this day in Program' in page.text
        assert 'data-exercise-card data-exercise-id=' not in page.text
        added = client.post(f'/sessions/{session_id}/exercises', data={'csrf_token': token, 'exercise_id': first['id']}, follow_redirects=False)
        assert added.status_code == 303
        page = client.get(url)
        assert 'data-exercise-name="Added only today"' in page.text
        assert 'data-exercise-name="Assigned to other day"' not in page.text
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM template_exercises WHERE split_day_id=?', (empty_day,)).fetchone()[0] == 0

def test_landing_secondary_tools_are_above_chart_and_collapsed():
    root = Path(__file__).resolve().parents[2]
    template = (root / 'app' / 'templates' / 'workouts' / 'workout_picker.html').read_text(encoding='utf-8')
    with TestClient(main.app) as client:
        page = client.get('/workout').text
        quick = page.index('<details class="workout-quick-set">')
        manage = page.index('<details class="cardio-entry-manager" data-cardio-entry-manager>')
        form = page.index('action="/cardio"', manage)
        end = page.index('</details>', form)
        chart = page.index('<div class="cardio-week-chart"', end)
        assert page.index('class="screen-options workout-options"') < manage < form < end < quick < chart
        assert '<form' not in page[chart:page.index('</main>', chart)]
