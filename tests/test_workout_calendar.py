import json
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app import main, workout_calendar
from app.baseline import install_baseline
from app.database import connect, migrate, transaction
from app.schema import MIGRATIONS
from app.training import add_exercise, create_session, log_set
from app.workout_calendar import (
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


def test_calendar_page_has_csrf_protected_move_action(monkeypatch):
    today = date(2026, 12, 16)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    monkeypatch.setattr(workout_calendar, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as database, transaction(database):
            split_id = database.execute(
                'SELECT id FROM split_templates WHERE is_active=1'
            ).fetchone()['id']
            database.execute(
                'INSERT INTO split_days(split_id,day_name,day_order) VALUES(?,?,?)',
                (split_id, 'Shoulders & Arms', 5),
            )
        response = client.get('/calendar')
        assert response.status_code == 200
        assert 'data-split-pattern-editor' in response.text
        assert 'datetime="2026-12-16"' in response.text
        assert 'aria-label="Wednesday 2026-12-16">12-16</time>' in response.text
        assert 'datetime="2026-12-17"' in response.text
        assert 'aria-label="Thursday 2026-12-17">12-17</time>' in response.text
        assert '<span class="calendar-today-label">Today</span>' in response.text
        assert response.text.count('data-calendar-day') == 7
        assert response.text.count('class="calendar-day') == 7
        assert 'class="card calendar-split-overview"' in response.text
        assert '<div class="calendar-pattern-details">' in response.text
        assert '<details class="calendar-pattern-details">' not in response.text
        assert 'calendar-split-edit-list' in response.text
        assert 'data-split-move="up"' not in response.text
        assert 'data-split-move="down"' not in response.text
        assert 'Delete day' in response.text
        assert 'Swipe a day up to reveal its options.' in response.text
        assert 'calendar-slot-exercises' in response.text
        assert 'data-calendar-zoom' not in response.text
        assert 'Day size' not in response.text
        assert '<a class="button-link secondary calendar-editor-toggle" href="/program#edit-split">Edit workout days</a>' in response.text
        assert '<span data-calendar-editor-toggle-label>Manage exercises</span>' in response.text
        assert 'aria-expanded="false"' in response.text
        assert 'Five upcoming workouts' not in response.text
        assert 'Five-day split' not in response.text
        assert '<strong title="Shoulders &amp; Arms">SA</strong>' not in response.text
        assert 'Shoulders &amp; Arms' in response.text
        assert 'id="calendar-week"' in response.text
        assert 'data-calendar-drag="all"' in response.text
        assert response.text.index('<section class="calendar-grid"') < response.text.index('<details class="calendar-controls">')
        assert '<summary class="calendar-workout-card" draggable="true"' in response.text
        assert 'calendar-workout-details' in response.text
        assert 'aria-label="Options for' in response.text
        assert 'Open workout' in response.text
        assert 'Workout actions' not in response.text
        assert 'Drag workouts' not in response.text
        assert 'name="csrf_token"' in response.text
        calendar_nav = response.text.split('<nav class="tabs"', 1)[1].split('</nav>', 1)[0]
        assert calendar_nav.index('href="/workout"') < calendar_nav.index('href="/calendar"') < calendar_nav.index('href="/account"')
        program_link = calendar_nav.split('href="/calendar"', 1)[1].split('</a>', 1)[0]
        assert 'aria-label="Program"' in program_link
        assert '<span>Program</span>' in program_link
        assert client.post('/calendar/move', data={
            'csrf_token': 'wrong', 'mode': 'all', 'target_date': '2026-12-18',
        }).status_code == 403


def test_split_pattern_can_save_reordered_days_and_rest_slots():
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as database:
            split_id = database.execute(
                'SELECT id FROM split_templates WHERE is_active=1'
            ).fetchone()['id']
            day_ids = [row['id'] for row in database.execute(
                'SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split_id,)
            ).fetchall()]
        new_pattern = [day_ids[-1], None, *day_ids[:-1], None]
        response = client.post('/calendar/split-pattern', data={
            'csrf_token': token,
            'pattern': ','.join('rest' if item is None else str(item) for item in new_pattern),
        }, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers['location'] == '/calendar?pattern_saved=1'
        with connect(main.settings.database_path) as database:
            stored = database.execute(
                'SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)
            ).fetchone()['pattern_json']
            names = {
                row['id']: row['day_name'] for row in database.execute(
                    'SELECT id,day_name FROM split_days WHERE split_id=?', (split_id,)
                ).fetchall()
            }
        assert json.loads(stored) == new_pattern
        page = client.get('/calendar?pattern_saved=1')
        assert 'Split order and rest days saved.' in page.text
        assert 'data-split-pattern-editor' in page.text
        split_rail = page.text.split('class="split-pattern-list calendar-split-edit-list"', 1)[1].split('</ol>', 1)[0]
        expected_names = ['Rest day' if day_id is None else names[day_id] for day_id in new_pattern]
        cursor = 0
        for name in expected_names:
            rendered_name = 'Rest day' if name == 'Rest day' else f'<strong>{name}</strong>'
            position = split_rail.index(rendered_name, cursor)
            cursor = position + len(name)


def test_calendar_editor_can_add_existing_and_create_new_exercises(monkeypatch):
    today = date(2026, 12, 16)
    monkeypatch.setattr(main, 'local_today', lambda: today)
    monkeypatch.setattr(workout_calendar, 'local_today', lambda: today)
    with TestClient(main.app) as client:
        client.get('/workout')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as database:
            split_id = _calendar_split(database)
            with transaction(database):
                day_id = database.execute(
                    'SELECT id FROM split_days WHERE split_id=? ORDER BY day_order LIMIT 1',
                    (split_id,),
                ).fetchone()['id']
                existing_id = add_exercise(database, 'Calendar library exercise')['id']

        page = client.get('/calendar')
        assert page.status_code == 200
        assert 'data-calendar-editor-toggle-label>Manage exercises</span>' in page.text
        assert 'Add an exercise to a day' in page.text
        assert 'Create a new exercise' in page.text
        assert 'data-exercise-search' in page.text
        assert 'name="primary_group"' in page.text
        assert 'name="target_reps_min"' in page.text
        assert 'Calendar library exercise' in page.text

        created = client.post(f'/program/days/{day_id}/custom-exercise', data={
            'csrf_token': token,
            'return_to': 'calendar',
            'name': 'Calendar-created cable raise',
            'primary_group': next(iter(main.MUSCLE_GROUPS)),
            'equipment': 'Cable',
            'units': 'kg',
            'target_sets': '4',
            'target_reps_min': '8',
            'target_reps_max': '12',
        }, follow_redirects=False)
        assert created.status_code == 303
        assert created.headers['location'] == (
            f'/calendar?exercise_day={day_id}&exercise_notice=added#calendar-exercise-editor'
        )
        editor = client.get(created.headers['location'])
        assert 'Exercise saved to your library and added to this day.' in editor.text
        with connect(main.settings.database_path) as database:
            created_id = database.execute(
                'SELECT id FROM exercises WHERE display_name=?',
                ('Calendar-created cable raise',),
            ).fetchone()['id']
            prescription = database.execute(
                'SELECT target_sets,target_reps_min,target_reps_max FROM template_exercises '
                'WHERE split_day_id=? AND exercise_id=?',
                (day_id, created_id),
            ).fetchone()
            assert tuple(prescription) == (4, 8, 12)

        added = client.post('/program/template-exercise', data={
            'csrf_token': token,
            'return_to': 'calendar',
            'split_day_id': day_id,
            'exercise_id': existing_id,
            'target_sets': 3,
            'target_reps_min': 6,
            'target_reps_max': 10,
        }, follow_redirects=False)
        assert added.status_code == 303
        assert added.headers['location'] == (
            f'/calendar?exercise_day={day_id}&exercise_notice=assigned#calendar-exercise-editor'
        )
        with connect(main.settings.database_path) as database:
            assert database.execute(
                'SELECT 1 FROM template_exercises WHERE split_day_id=? AND exercise_id=?',
                (day_id, existing_id),
            ).fetchone()
