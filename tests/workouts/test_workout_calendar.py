import json
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app import main
from app.workouts import calendar as workout_calendar
from app.programs.baseline import install_baseline
from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.workouts.training import add_exercise, create_session, log_set
from app.workouts.calendar import (
    calendar_days,
    move_schedule,
    prepare_schedule,
    short_day_name,
)


def _calendar_split(database):
    with transaction(database):
        install_baseline(database)
        split_id = database.execute(
            'SELECT id FROM split_templates WHERE is_active=1'
        ).fetchone()['id']
        database.execute(
            'INSERT INTO split_days(split_id,day_name,day_order) VALUES(?,?,?)',
            (split_id, 'Shoulders & Arms', 5),
        )
    return split_id


def test_calendar_starts_with_sharms_and_plans_five_sessions():
    today = date(2026, 12, 16)
    with connect(':memory:') as database:
        migrate(database, MIGRATIONS)
        split_id = _calendar_split(database)
        with transaction(database):
            entries = prepare_schedule(database, split_id, today)
        assert [(row['day_name'], row['planned_date']) for row in entries] == [
            ('Shoulders & Arms', '2026-12-17'),
            ('Lower 2 — Deadlift emphasis', '2026-12-19'),
            ('Upper 2 — Hypertrophy emphasis', '2026-12-20'),
            ('Shoulders & Arms', '2026-12-22'),
            ('Lower 1 — Squat emphasis', '2026-12-23'),
        ]
        days = calendar_days(entries, today)
        assert len(days) == 7
        assert [day['date'] for day in days] == [
            f'2026-12-{day:02d}' for day in range(16, 23)
        ]
        assert [(day['date'], day['entry'] is None) for day in days[:3]] == [
            ('2026-12-16', True), ('2026-12-17', False), ('2026-12-18', True),
        ]
        assert [
            day['entry']['short_name'] for day in days if day['entry']
        ] == ['SA', 'L2', 'U2', 'SA']


def test_calendar_short_labels_keep_unrecognized_names():
    assert [
        short_day_name(name) for name in (
            'Lower 1 — Squat emphasis',
            'Upper 1 — Strength emphasis',
            'Shoulders & Arms',
            'Lower 2 — Deadlift emphasis',
            'Upper 2 — Hypertrophy emphasis',
        )
    ] == ['L1', 'U1', 'SA', 'L2', 'U2']
    assert short_day_name('Mobility') == 'Mobility'


def test_missed_workout_shifts_all_future_entries_one_day():
    today = date(2026, 12, 16)
    with connect(':memory:') as database:
        migrate(database, MIGRATIONS)
        split_id = _calendar_split(database)
        with transaction(database):
            prepare_schedule(database, split_id, today)
        with transaction(database):
            entries = prepare_schedule(database, split_id, today + timedelta(days=2))
        assert [row['planned_date'] for row in entries] == [
            '2026-12-18', '2026-12-20', '2026-12-21', '2026-12-23', '2026-12-24',
        ]
        assert entries[0]['day_name'] == 'Shoulders & Arms'


def test_logged_planned_workout_advances_without_shifting_remaining_plan():
    today = date(2026, 12, 16)
    with connect(':memory:') as database:
        migrate(database, MIGRATIONS)
        split_id = _calendar_split(database)
        with transaction(database):
            initial = prepare_schedule(database, split_id, today)
        sharms_id = initial[0]['split_day_id']
        with transaction(database):
            exercise = add_exercise(database, 'Calendar test exercise')
            session = create_session(database, sharms_id)
            log_set(database, session['id'], exercise['id'], 5, 25, 'kg', 'calendar-completed')
            database.execute(
                'UPDATE sessions SET workout_date=? WHERE id=?',
                ('2026-12-17', session['id']),
            )
        with transaction(database):
            entries = prepare_schedule(database, split_id, date(2026, 12, 18))
        assert [row['day_name'] for row in entries] == [
            'Lower 2 — Deadlift emphasis',
            'Upper 2 — Hypertrophy emphasis',
            'Shoulders & Arms',
            'Lower 1 — Squat emphasis',
            'Upper 1 — Strength emphasis',
        ]
        assert entries[0]['planned_date'] == '2026-12-19'


def test_drag_moves_cascade_and_preserve_order():
    today = date(2026, 12, 16)
    with connect(':memory:') as database:
        migrate(database, MIGRATIONS)
        split_id = _calendar_split(database)
        with transaction(database):
            entries = prepare_schedule(database, split_id, today)
        with transaction(database):
            move_schedule(database, split_id, mode='all', target_date='2026-12-20', today=today)
            moved = prepare_schedule(database, split_id, today)
        assert [row['planned_date'] for row in moved] == [
            '2026-12-20', '2026-12-22', '2026-12-23', '2026-12-25', '2026-12-26',
        ]
        target = date.fromisoformat(moved[2]['planned_date']) + timedelta(days=2)
        with transaction(database):
            move_schedule(
                database, split_id, mode='one', position=moved[2]['position'],
                target_date=target.isoformat(), today=today,
            )
            after_one = prepare_schedule(database, split_id, today)
        assert [row['planned_date'] for row in after_one] == [
            '2026-12-20', '2026-12-22', '2026-12-25', '2026-12-27', '2026-12-28',
        ]
        assert [row['sequence_index'] for row in after_one] == [row['sequence_index'] for row in entries]


def test_drop_four_days_ahead_onto_today_skips_only_prior_plans(monkeypatch):
    today = date(2026, 12, 16)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    monkeypatch.setattr(workout_calendar, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        with connect(main.settings.database_path) as database:
            split_id = _calendar_split(database)
            with transaction(database):
                initial = prepare_schedule(database, split_id, today)
                session = create_session(database, initial[0]['split_day_id'])
                exercise = add_exercise(database, 'History exercise')
                log_set(database, session['id'], exercise['id'], 5, 25, 'kg', 'saved-history')
                database.execute(
                    "UPDATE sessions SET workout_date=?,status='completed' WHERE id=?",
                    ('2026-12-15', session['id']),
                )

        page = client.get('/calendar')
        assert 'data-origin-date="2026-12-20" data-position="3"' in page.text
        move = {
            'csrf_token': client.cookies['csrf_token'], 'mode': 'one_skip_prior',
            'position': 3, 'target_date': today.isoformat(),
        }
        for invalid in [{'target_date': '2026-12-15'}, {'target_date': '2026-12-17'},
                        {'position': 999}, {'mode': 'one'}]:
            assert client.post('/calendar/move', data=move | invalid).status_code == 422

        response = client.post('/calendar/move', data=move)
        assert response.status_code == 200
        assert 'data-origin-date="2026-12-16" data-position="3"' in response.text
        reloaded = client.get('/calendar')
        assert [(day['entry']['short_name'] if day['entry'] else None)
                for day in reloaded.context['days']] == ['U2', None, 'SA', 'L1', 'U1', None, 'SA']
        assert [row['position'] for row in reloaded.context['entries']] == [3, 4, 5, 6, 7]
        with connect(main.settings.database_path) as database:
            assert database.execute(
                "SELECT 1 FROM sessions s JOIN performed_sets p ON p.session_id=s.id "
                "WHERE s.id=? AND s.status='completed' AND s.workout_date='2026-12-15' "
                "AND p.deleted_at IS NULL", (session['id'],),
            ).fetchone()


def test_calendar_page_has_csrf_protected_move_action(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    with TestClient(main.app) as client:
        response = client.get('/calendar')
        assert response.status_code == 200
        assert response.text.count('data-calendar-day') == 7
        assert 'href="/program/splits/overview"' in response.text
        assert 'calendar-workout-details' in response.text
        assert client.post('/calendar/move', data={'csrf_token':'wrong','mode':'all','target_date':'2026-12-18'}).status_code == 403

def test_split_pattern_can_save_reordered_days_and_rest_slots():
    with TestClient(main.app) as client:
        client.get('/calendar')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db:
            split_id = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
            days = [r['id'] for r in db.execute('SELECT id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order', (split_id,))]
        pattern = [days[-1], None, *days[:-1], None]
        result = client.post('/program/split-pattern', data={'csrf_token':token, 'pattern':','.join('rest' if x is None else str(x) for x in pattern)}, follow_redirects=False)
        assert result.status_code == 303
        with connect(main.settings.database_path) as db:
            assert json.loads(db.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)).fetchone()[0]) == pattern
        assert 'data-saved-editor' in client.get(f'/program/splits?edit={split_id}').text

def test_calendar_split_forms_return_to_calendar_and_keep_saved_order():
    with TestClient(main.app) as client:
        client.get('/calendar')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db:
            days = db.execute('SELECT d.id FROM split_days d JOIN split_templates t ON t.id=d.split_id WHERE t.is_active=1 AND d.day_order>0 ORDER BY d.day_order').fetchall()
        ordered = [str(day['id']) for day in reversed(days)]
        ordered.insert(1, 'rest')
        result = client.post('/program/split-pattern', data={'csrf_token':token,'pattern':','.join(ordered),'return_to':'calendar'}, follow_redirects=False)
        assert result.headers['location'] == '/calendar?pattern_saved=1#split-overview'
        assert client.get('/calendar').status_code == 200

def test_save_split_accepts_repeated_workouts_and_keeps_invalid_edits_off_disk():
    with TestClient(main.app) as client:
        client.get('/calendar')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as db:
            split_id = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
            days = [r['id'] for r in db.execute('SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split_id,))]
        pattern = [days[1],None,days[0],days[1],*days[2:]]
        headers = {'Accept':'application/json'}
        result = client.post('/program/split-pattern', headers=headers, data={'csrf_token':token,'pattern':','.join('rest' if x is None else str(x) for x in pattern)})
        assert result.status_code == 200
        invalid = client.post('/program/split-pattern', headers=headers, data={'csrf_token':token,'pattern':str(days[0])})
        assert invalid.status_code == 422
        with connect(main.settings.database_path) as db:
            assert json.loads(db.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)).fetchone()[0]) == pattern

def test_calendar_edit_buttons_update_synthetic_days_and_preserve_return_route():
    with TestClient(main.app) as client:
        client.get('/calendar')
        token = client.cookies['csrf_token']
        response = client.post('/program/split', data={'csrf_token':token,'name':'QA split','days':'QA Upper\nQA Lower','return_to':'calendar'}, follow_redirects=False)
        assert response.headers['location'].startswith('/calendar')
        with connect(main.settings.database_path) as db:
            split_id = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
        assert 'QA split' in client.get(f'/program/splits?edit={split_id}').text
