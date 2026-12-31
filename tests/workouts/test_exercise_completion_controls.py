from fastapi.testclient import TestClient

from app import main
from app.database.connection import connect, transaction
from app.workouts.training import add_exercise, add_session_exercise, assign_template_exercise, create_session, create_split, log_set


def test_completion_controls_persist_for_planned_and_extra_exercises():
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db, transaction(db):
            split = create_split(db, 'Completion controls QA', ['Upper'])
            day = db.execute('SELECT id FROM split_days WHERE split_id=?', (split['id'],)).fetchone()[0]
            planned = add_exercise(db, 'Completion QA Bench')['id']
            extra = add_exercise(db, 'Completion QA Row')['id']
            assign_template_exercise(db, day, planned, 1, 6, 8)
            session = create_session(db, day)
            other_session = create_session(db, day)
            add_session_exercise(db, session['id'], extra)
            log_set(db, session['id'], planned, 7, 60, 'lb', 'completion-qa-set')
        url = f"/?session_id={session['id']}"
        html = client.get(url).text
        assert html.count('data-save-button') == 1
        assert html.count('data-complete-exercise') == 1
        assert 'class="workout-dock-actions"' in html
        assert 'data-completed-exercise-ids=\'[]\'' in html
        # Reaching a target logs a set, not a manual completion.
        for exercise in (planned, extra):
            completion = f"/sessions/{session['id']}/exercises/{exercise}/completion"
            assert client.post(completion, data={'csrf_token': 'bad', 'completed': 'true'}).status_code == 403
            for _ in range(2):
                assert client.post(completion, data={'csrf_token': token, 'completed': 'true'}).json() == {'ok': True}
        html = client.get(url).text
        assert html.count('data-complete="true"') == 2
        with connect(main.settings.database_path) as db:
            rows = db.execute('SELECT exercise_id FROM session_exercise_completions WHERE session_id=?', (session['id'],)).fetchall()
            assert {r['exercise_id'] for r in rows} == {planned, extra}
            assert db.execute('SELECT COUNT(*) FROM session_exercise_completions WHERE session_id=?', (other_session['id'],)).fetchone()[0] == 0
        completion = f"/sessions/{session['id']}/exercises/{extra}/completion"
        assert client.post(completion, data={'csrf_token': token, 'completed': 'false'}).json() == {'ok': True}
        assert client.get(url).text.count('data-complete="true"') == 1
        assert client.post(completion, data={'csrf_token': token, 'completed': 'true'}).json() == {'ok': True}
        assert client.post(f"/sessions/{session['id']}/complete", data={'csrf_token': token}, follow_redirects=False).status_code == 303
        assert client.post(completion, data={'csrf_token': token, 'completed': 'false'}).status_code == 404
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT status FROM sessions WHERE id=?', (session['id'],)).fetchone()[0] == 'completed'
            assert db.execute('SELECT COUNT(*) FROM performed_sets WHERE session_id=?', (session['id'],)).fetchone()[0] == 1
