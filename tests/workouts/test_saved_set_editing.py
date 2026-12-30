from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.database.connection import connect, transaction
from app.workouts.training import create_session, log_set, record_set_effort


def test_live_workout_shows_finish_before_collapsible_newest_first_sets():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db, transaction(db):
            exercise = db.execute('SELECT id FROM exercises LIMIT 1').fetchone()['id']
            session = create_session(db, name='Recent sets')
            older, _ = log_set(db, session['id'], exercise, 5, 40, 'kg', 'order-first')
            newer, _ = log_set(db, session['id'], exercise, 8, 50, 'kg', 'order-second')

        page = client.get(f"/?session_id={session['id']}").text
        finish_position = page.index('class="workout-end-actions"')
        history_position = page.index('class="card workout-history" id="saved-sets" data-session-history>')
        assert finish_position < history_position
        assert 'data-session-history open' not in page
        assert page.index(f'data-set-id="{newer["id"]}"') < page.index(f'data-set-id="{older["id"]}"')
        css = (Path(__file__).resolve().parents[2] / 'app' / 'static' / 'app.css').read_text(encoding='utf-8')
        assert '.workout-tools-grid > .workout-end-actions { grid-column:1/-1; margin:0; }' in css


def test_edit_selected_set_preserves_other_sets_and_completed_history():
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db, transaction(db):
            exercise = db.execute('SELECT id FROM exercises LIMIT 1').fetchone()[0]
            session = create_session(db, name='Editable workout')
            first, _ = log_set(db, session['id'], exercise, 5, 40, 'kg', 'first')
            second, _ = log_set(db, session['id'], exercise, 8, 50, 'kg', 'second')
            record_set_effort(db, first['id'], 8, 2)
            other = create_session(db, name='Other workout')
            foreign, _ = log_set(db, other['id'], exercise, 6, 30, 'kg', 'foreign')
            original = dict(first)
            untouched = dict(second)
        payload = dict(csrf_token=token, session_id=session['id'], set_id=first['id'],
                       reps=7, load=45, units='kg')
        assert client.post('/sets/edit', data={**payload, 'csrf_token': 'bad'}).status_code == 403
        assert client.post('/sets/edit', data={**payload, 'set_id': foreign['id']}).status_code == 404
        assert client.post('/sets/edit', data={**payload, 'set_id': 999999}).status_code == 404
        for invalid in ({'reps': 'nan'}, {'load': 'inf'}, {'load': -1}, {'units': 'stone'}):
            assert client.post('/sets/edit', data={**payload, **invalid}).status_code == 422
        response = client.post('/sets/edit', data=payload, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers['location'].endswith(f"#set-{first['id']}")
        page = client.get(response.headers['location']).text
        assert 'View &amp; edit saved sets' in page
        assert f'name="set_id" value="{first["id"]}"' in page
        assert f'name="set_id" value="{second["id"]}"' in page
        with connect(main.settings.database_path) as db:
            edited = dict(db.execute('SELECT * FROM performed_sets WHERE id=?', (first['id'],)).fetchone())
            assert edited == {**original, 'reps': 7, 'load': 45, 'units': 'kg'}
            assert dict(db.execute('SELECT * FROM performed_sets WHERE id=?', (second['id'],)).fetchone()) == untouched
            effort = db.execute('SELECT rpe,rir FROM set_effort WHERE performed_set_id=?', (first['id'],)).fetchone()
            assert tuple(effort) == (8, 2)
        client.post(f'/sessions/{session["id"]}/complete', data={'csrf_token': token})
        assert client.post('/sets/edit', data=payload).status_code == 404
        with connect(main.settings.database_path) as db:
            totals = db.execute('SELECT * FROM session_totals WHERE session_id=?', (session['id'],)).fetchone()
            assert totals['total_reps'] == 15
            assert totals['total_volume'] == 715
        client.post(f'/sessions/{session["id"]}/reopen', data={'csrf_token': token})
        assert client.post('/sets/edit', data={**payload, 'load': ''}, follow_redirects=False).status_code == 303
        client.post('/sets/undo', data={'csrf_token': token, 'session_id': session['id']})
        assert client.post('/sets/edit', data={**payload, 'set_id': second['id']}).status_code == 404


def test_delete_selected_set_is_scoped_and_updates_totals():
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db, transaction(db):
            exercise = db.execute('SELECT id FROM exercises LIMIT 1').fetchone()[0]
            session = create_session(db, name='Delete selected')
            first, _ = log_set(db, session['id'], exercise, 5, 40, 'kg', 'delete-first')
            middle, _ = log_set(db, session['id'], exercise, 8, 50, 'kg', 'delete-middle')
            last, _ = log_set(db, session['id'], exercise, 6, 30, 'kg', 'delete-last')
            other = create_session(db, name='Other workout')
            foreign, _ = log_set(db, other['id'], exercise, 7, 40, 'kg', 'delete-foreign')
            record_set_effort(db, middle['id'], 8, 2)
        payload = dict(csrf_token=token, session_id=session['id'], set_id=middle['id'])
        page = client.get(f"/?session_id={session['id']}").text
        assert 'formaction="/sets/delete"' in page and 'data-delete-set-button' in page
        assert client.post('/sets/delete', data={**payload, 'csrf_token': 'bad'}).status_code == 403
        assert client.post('/sets/delete', data={**payload, 'set_id': foreign['id']}).status_code == 404
        assert client.post('/sets/delete', data={**payload, 'set_id': 999999}).status_code == 404
        response = client.post('/sets/delete', data=payload, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers['location'].endswith('#saved-sets')
        page = client.get(response.headers['location']).text
        assert f'data-set-id="{middle["id"]}"' not in page
        assert f'data-set-id="{first["id"]}"' in page
        assert f'data-set-id="{last["id"]}"' in page
        assert 'data-logged-set-count>2<' in page
        assert client.post('/sets/delete', data=payload).status_code == 404
        with connect(main.settings.database_path) as db:
            deleted = dict(db.execute('SELECT * FROM performed_sets WHERE id=?', (middle['id'],)).fetchone())
            assert deleted['deleted_at'] is not None
            for unchanged in (first, last, foreign):
                assert dict(db.execute('SELECT * FROM performed_sets WHERE id=?', (unchanged['id'],)).fetchone()) == dict(unchanged)
            assert db.execute('SELECT rpe FROM set_effort WHERE performed_set_id=?', (middle['id'],)).fetchone()[0] == 8
        client.post(f'/sessions/{session["id"]}/complete', data={'csrf_token': token})
        assert client.post('/sets/delete', data={**payload, 'set_id': first['id']}).status_code == 404
        with connect(main.settings.database_path) as db:
            totals = db.execute('SELECT * FROM session_totals WHERE session_id=?', (session['id'],)).fetchone()
            assert totals['total_reps'] == 11
            assert totals['total_volume'] == 380
