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

        assert 'data-calendar-zoom' not in response.text
        assert 'Day size' not in response.text
        assert '<h1>Program</h1>' in response.text
        assert 'calendar-split-overview' not in response.text
        assert 'Five upcoming workouts' not in response.text
        assert 'Five-day split' not in response.text
        assert '<strong title="Shoulders &amp; Arms">SA</strong>' not in response.text
        assert 'id="calendar-week"' in response.text
        assert 'href="#split-overview"' in response.text
        assert 'href="#edit-split"' in response.text
        assert response.text.index('id="calendar-week"') < response.text.index('id="split-overview"') < response.text.index('id="edit-split"')
        assert 'name="return_to" value="calendar"' in response.text
        assert 'data-split-pattern-editor data-editing="false"' in response.text
        assert response.text.index('data-split-edit-toggle') < response.text.index('data-split-pattern-list')
        assert 'data-split-cancel data-edit-only hidden' in response.text
        assert 'data-split-save data-edit-only hidden' in response.text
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
        response = client.post('/program/split-pattern', data={
            'csrf_token': token,
            'pattern': ','.join('rest' if item is None else str(item) for item in new_pattern),
        }, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers['location'] == '/program?pattern_saved=1#split-overview'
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
        page = client.get('/program?pattern_saved=1')
        assert 'Split changes saved' in page.text
        assert 'data-split-pattern-editor' in page.text
        assert 'data-split-axis="vertical"' in page.text
        assert 'data-split-edit-toggle' in page.text
        assert 'calendar-split-edit-list' not in page.text
        split_rail = page.text.split('class="split-pattern-list program-split-cycle-list"', 1)[1].split('</ol>', 1)[0]
        expected_names = ['Rest day' if day_id is None else names[day_id] for day_id in new_pattern]
        cursor = 0
        for name in expected_names:
            rendered_name = 'Rest day' if name == 'Rest day' else f'<strong>{name}</strong>'
            position = split_rail.index(rendered_name, cursor)
            cursor = position + len(name)


def test_calendar_split_forms_return_to_calendar_and_keep_saved_order():
    with TestClient(main.app) as client:
        client.get('/calendar')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as database:
            days = database.execute('SELECT d.id FROM split_days d JOIN split_templates t ON t.id=d.split_id WHERE t.is_active=1 ORDER BY d.day_order').fetchall()
        ordered = [str(day['id']) for day in reversed(days)]
        ordered.insert(1, 'rest')
        saved = client.post('/program/split-pattern', data={
            'csrf_token': token, 'pattern': ','.join(ordered), 'return_to':'calendar',
        }, follow_redirects=False)
        assert saved.status_code == 303
        assert saved.headers['location'] == '/calendar?pattern_saved=1#split-overview'
        calendar = client.get(saved.headers['location']).text
        assert 'Split changes saved' in calendar
        rail = calendar.split('data-split-pattern-list', 1)[1].split('</ol>', 1)[0]
        assert sorted(rail.index(f'data-token="{value}"') for value in ordered) == [
            rail.index(f'data-token="{value}"') for value in ordered
        ]
        day_id = days[0]['id']
        renamed = client.post(f'/program/days/{day_id}/rename', data={
            'csrf_token':token, 'name':'Inline split day', 'return_to':'calendar',
        }, follow_redirects=False)
        assert renamed.headers['location'] == f'/calendar?exercise_day={day_id}#split-day-{day_id}'
        assert f'id="split-day-{day_id}" open' in client.get(renamed.headers['location']).text


def test_save_split_accepts_repeated_workouts_and_keeps_invalid_edits_off_disk():
    with TestClient(main.app) as client:
        client.get('/calendar')
        token = client.cookies['csrf_token']
        with connect(main.settings.database_path) as database:
            split_id = database.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
            days = [row['id'] for row in database.execute(
                'SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split_id,),
            )]
        repeated_cycle = [days[1], None, days[0], days[1], *days[2:]]
        fields = {'csrf_token':token, 'return_to':'calendar'}
        headers = {'Accept':'application/json'}
        result = client.post('/program/split-pattern', headers=headers, data={
            **fields, 'pattern': ','.join('rest' if item is None else str(item) for item in repeated_cycle),
        })
        assert result.status_code == 200
        assert result.json()['redirect'] == '/calendar?pattern_saved=1#split-overview'
        page = client.get(result.json()['redirect']).text
        assert page.count(f'data-token="{days[1]}"') == 2
        invalid = client.post('/program/split-pattern', headers=headers, data={
            **fields, 'pattern': str(days[0]),
        })
        assert invalid.status_code == 422
        assert 'Keep every workout day' in invalid.json()['detail']
        with connect(main.settings.database_path) as database:
            saved = database.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)).fetchone()
            ordered_ids = [row['id'] for row in database.execute(
                'SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split_id,),
            )]
        assert json.loads(saved['pattern_json']) == repeated_cycle
        assert ordered_ids == [days[1], days[0], *days[2:]]


def test_calendar_edit_buttons_update_synthetic_days_and_preserve_return_route():
    with TestClient(main.app) as client:
        client.get('/calendar')
        data = {'csrf_token':client.cookies['csrf_token'], 'return_to':'calendar'}
        def click(url, fields):
            reply = client.post(url, data={**data, **fields}, follow_redirects=False)
            assert reply.status_code == 303
            assert reply.headers['location'].startswith('/calendar')
            rendered = client.get(reply.headers['location'])
            assert rendered.status_code == 200
            return rendered.text
        click('/program/split', {'name':'QA split', 'days':'QA Upper\nQA Lower'})
        with connect(main.settings.database_path) as database:
            split_id = database.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
            upper, lower = [row['id'] for row in database.execute(
                'SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split_id,),
            )]
        assert 'QA renamed split' in click(f'/program/splits/{split_id}/rename', {'name':'QA renamed split'})
        assert 'QA changed day' in click(f'/program/days/{upper}/rename', {'name':'QA changed day'})
        assert 'QA demo curl' in click(f'/program/days/{upper}/custom-exercise', {'name':'QA demo curl', 'primary_group':'Biceps'})
        with connect(main.settings.database_path) as database:
            item = database.execute('SELECT id FROM template_exercises WHERE split_day_id=?', (upper,)).fetchone()['id']
        assert '8&ndash;10 reps' in click(f'/program/template-exercises/{item}/edit', {'target_sets':3,'target_reps_min':8,'target_reps_max':10})
        assert 'QA demo curl' not in click(f'/program/template-exercises/{item}/delete', {})
        assert 'QA Lower' not in click(f'/program/days/{lower}/delete', {})
