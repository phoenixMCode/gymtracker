import json
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app import main
from app.database.connection import connect, migrate, transaction
from app.programs.phases import (
    PHASE_TARGETS,
    add_phase,
    local_today,
    phase_on,
    phase_targets,
    reset_request_timezone,
    set_request_timezone,
    stamp_session,
    timezone_name,
)
from app.database.schema import MIGRATIONS
from app.workouts.training import add_exercise, get_or_create_session, log_set


def test_phase_targets_preserve_fixed_sets_and_manual_custom():
    items = [dict(classification='Primary compound', target_sets=7, target_reps_min=9, target_reps_max=11, fixed_sets=None),
             dict(classification='Isolation', target_sets=1, fixed_sets=1),
             dict(classification='Explosive power', target_sets=None, fixed_sets=None)]
    strength = phase_targets(items, {'kind': 'strength'})
    assert (strength[0]['target_sets'], strength[0]['target_reps_min'], strength[0]['target_reps_max']) == (4, 3, 5)
    assert strength[1]['target_sets'] == 1
    for kind in PHASE_TARGETS:
        assert phase_targets(items, {'kind': kind})[2]['target_reps_max'] <= 3
        assert phase_targets(items, {'kind': kind})[1]['target_sets'] == 1
    assert phase_targets(items, {'kind': 'custom'}) == items
    assert phase_targets(items, None) == items
    assert items[0]['target_sets'] == 7


def test_scheduled_phase_updates_live_targets_without_changing_template():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db:
            # Startup installs the baseline; use its first day and exercise.
            day = db.execute('SELECT d.id FROM split_days d JOIN split_templates t ON t.id=d.split_id WHERE t.is_active=1 ORDER BY d.day_order').fetchone()
            item = db.execute('SELECT * FROM template_exercises WHERE split_day_id=? ORDER BY exercise_order', (day['id'],)).fetchone()
            before = tuple(item)
            with transaction(db):
                add_phase(db, 'Strength test', 'strength', local_today().isoformat(), local_today().isoformat())
        started = client.post(
            '/workouts/start',
            data={'csrf_token': client.cookies['csrf_token'], 'split_day_id': day['id']},
            follow_redirects=False,
        )
        html = client.get(started.headers['location']).text
        assert 'data-target-sets="4"' in html
        assert 'data-target-reps-min="3"' in html
        assert 'data-target-reps-max="5"' in html
        assert 'data-reps="3"' in html
        with connect(main.settings.database_path) as db:
            assert tuple(db.execute('SELECT * FROM template_exercises WHERE id=?', (item['id'],)).fetchone()) == before


def test_toronto_date_uses_local_midnight(monkeypatch):
    monkeypatch.setenv('DISPLAY_TIMEZONE','America/Toronto')
    assert local_today(datetime(2026,11,25,2,tzinfo=UTC))==date(2026,11,24)
    assert local_today(datetime(2026,7,2,3,tzinfo=UTC))==date(2026,7,1)


def test_browser_timezone_overrides_server_timezone_for_request(monkeypatch):
    monkeypatch.setenv('DISPLAY_TIMEZONE', 'UTC')
    token = set_request_timezone('Pacific/Auckland')
    try:
        assert timezone_name() == 'Pacific/Auckland'
        assert local_today(datetime(2026, 12, 20, 11, 30, tzinfo=UTC)) == date(2026, 12, 21)
    finally:
        reset_request_timezone(token)
    assert timezone_name() == 'UTC'


def test_account_displays_valid_device_timezone_cookie(monkeypatch):
    monkeypatch.setenv('DISPLAY_TIMEZONE', 'UTC')
    with TestClient(main.app) as client:
        client.cookies.set('device_timezone', 'Pacific%2FAuckland')
        response = client.get('/account')
    assert response.status_code == 200
    assert '<dd>Pacific/Auckland</dd>' in response.text


def test_phase_boundaries_overlap_and_snapshot():
    with connect(':memory:') as db:
        migrate(db,MIGRATIONS)
        a=add_phase(db,'Eccentric','eccentric','2026-11-01','2026-11-14',tempo='5-0-1')
        b=add_phase(db,'Isometric','isometric','2026-11-15','2026-11-28')
        assert phase_on(db,date(2026,11,14))['id']==a
        assert phase_on(db,date(2026,11,15))['id']==b
        with pytest.raises(ValueError):add_phase(db,'Overlap','custom','2026-11-14','2026-11-15')
        session=get_or_create_session(db,None)
        stamp_session(db,session['id'],date(2026,11,14))
        exercise=add_exercise(db,'Squat')
        log_set(db,session['id'],exercise['id'],5,100,'lb','phase-test')
        stamp_session(db,session['id'],date(2026,11,15))
        saved=db.execute('SELECT * FROM sessions WHERE id=?',(session['id'],)).fetchone()
        assert saved['workout_date']=='2026-11-14'
        assert json.loads(saved['phase_snapshot'])['tempo']=='5-0-1'


def test_schedule_phase_csrf_and_render():
    with TestClient(main.app) as client:
        client.get('/program')
        data={'name':'Block 1','kind':'eccentric','starts_on':'2026-12-01','ends_on':'2026-12-14','csrf_token':'bad'}
        assert client.post('/program/phases',data=data).status_code==403
        data['csrf_token']=client.cookies['csrf_token']
        assert client.post('/program/phases',data=data).status_code==200
        assert 'Block 1' in client.get('/program').text
        assert client.post('/program/phases',data=data).status_code==422
        with connect(main.settings.database_path) as db:
            day_id = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()['id']
        started = client.post(
            '/workouts/start',
            data={'csrf_token': client.cookies['csrf_token'], 'split_day_id': day_id},
            follow_redirects=False,
        )
        assert 'Workout date:' in client.get(started.headers['location']).text
