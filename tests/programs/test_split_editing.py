import json

import pytest

from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.workouts.training import (
    create_split,
    delete_split_day,
    move_split_day,
    reorder_split_days,
    rename_split,
    rename_split_day,
)


def test_upper_lower_split_can_be_renamed_and_days_reordered():
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        split = create_split(db, 'Upper / Lower', ['Upper 1','Lower 1','Upper 2','Lower 2'])
        with transaction(db):
            rename_split(db, split['id'], 'My split')
        days = db.execute('SELECT id,day_name,day_order FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],)).fetchall()
        assert [row['day_name'] for row in days] == ['Upper 1','Lower 1','Upper 2','Lower 2']
        with transaction(db):
            rename_split_day(db, days[0]['id'], 'Push strength')
            move_split_day(db, days[1]['id'], -1)
        updated = db.execute('SELECT day_name,day_order FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],)).fetchall()
        assert updated[0]['day_name'] == 'Lower 1'


def test_split_day_delete_reindexes_remaining_days():
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        split = create_split(db, 'Upper / Lower', ['Upper 1','Lower 1','Upper 2','Lower 2'])
        day = db.execute('SELECT id FROM split_days WHERE split_id=? ORDER BY day_order LIMIT 1 OFFSET 1', (split['id'],)).fetchone()
        with transaction(db):
            delete_split_day(db, day['id'])
        remaining = db.execute('SELECT day_name,day_order FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],)).fetchall()
        assert [row['day_name'] for row in remaining] == ['Upper 1','Upper 2','Lower 2']
        assert [row['day_order'] for row in remaining] == [1,2,3]


def test_reorder_split_days_requires_exact_active_split_membership():
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        split = create_split(db, 'Test split', ['Day A', 'Day B', 'Day C'])
        ids = [row['id'] for row in db.execute('SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],))]
        with transaction(db):
            reorder_split_days(db, split['id'], [ids[2], ids[0], ids[1]])
        rows = db.execute('SELECT id,day_order FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],)).fetchall()
        assert [row['id'] for row in rows] == [ids[2], ids[0], ids[1]]
        assert [row['day_order'] for row in rows] == [1, 2, 3]
        with pytest.raises(ValueError, match='every workout day exactly once'):
            with transaction(db):
                reorder_split_days(db, split['id'], [ids[2], ids[2], ids[0]])


def test_program_split_order_post_persists_without_changing_calendar_rest_slots():
    from fastapi.testclient import TestClient

    from app import main
    from app.programs.baseline import install_baseline
    from app.workouts.calendar import save_calendar_pattern

    client = TestClient(main.app)
    with connect(main.settings.database_path) as db, transaction(db):
        install_baseline(db)
        split_id = db.execute('SELECT id FROM split_templates WHERE is_active=1 LIMIT 1').fetchone()['id']
        ids = [row['id'] for row in db.execute('SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split_id,))]
        calendar_pattern = [ids[0], None, *ids[1:], None]
        save_calendar_pattern(db, split_id, calendar_pattern)

    page = client.get('/program')
    assert page.status_code == 200
    token = client.cookies['csrf_token']
    reordered = [ids[-1], *ids[:-1]]
    response = client.post('/program/split-pattern', data={
        'csrf_token':token, 'pattern':','.join(map(str, reordered)),
    }, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/program?pattern_saved=1#split-overview'
    with connect(main.settings.database_path) as db:
        saved_ids = [row['id'] for row in db.execute('SELECT id FROM split_days WHERE split_id=? ORDER BY day_order', (split_id,))]
        saved_pattern = json.loads(db.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)).fetchone()['pattern_json'])
    assert saved_ids == reordered
    assert saved_pattern == reordered
    reloaded = client.get('/program')
    assert reloaded.status_code == 200
    assert 'href="/program/splits"' in reloaded.text
    assert 'data-saved-editor' in client.get(f'/program/splits?edit={split_id}').text



def test_edit_split_links_and_save_return_to_open_day():
    from fastapi.testclient import TestClient
    from app import main

    with TestClient(main.app) as client:
        assert 'href="/program/splits"' in client.get('/program').text
        assert 'href="/program/splits/overview"' in client.get('/calendar').text
        assert 'href="/program/splits"' in client.get('/overview/heavy').text
        with connect(main.settings.database_path) as db:
            split_id = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
        page = client.get(f'/program/splits?edit={split_id}')
        assert page.status_code == 200 and 'data-saved-editor' in page.text
