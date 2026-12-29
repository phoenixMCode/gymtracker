import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import main
from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.programs import saved_splits as saved
from app.workouts.calendar import prepare_schedule
from app.workouts.training import create_session, create_split, assign_template_exercise


def seed(db):
    split = create_split(db, 'Original', ['Push', 'Pull'])
    days = saved.revision_days(db, split['id'])
    eid = db.execute("INSERT INTO exercises(stable_id,display_name) VALUES('test','Press')").lastrowid
    assign_template_exercise(db, days[0]['id'], eid, 3, 6, 10)
    return split['id'], days[0]['id'], eid


def test_duplicate_edit_activate_preserves_sessions_and_calendar():
    today = date(2026, 12, 28)
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        with transaction(db):
            original, day, eid = seed(db)
            session = create_session(db, day)
            before = prepare_schedule(db, original, today)
            copied = saved.duplicate(db, original, 'Copy')
        assert db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id'] == original
        copied_days = saved.revision_days(db, copied)
        item = copied_days[0]['items'][0]
        assert item['target_sets'] == 3 and item['exercise_id'] == eid
        with transaction(db):
            saved.save_revision(db, copied, 'Edited copy', [
                {'day_id': copied_days[1]['id'], 'name': 'Pull first', 'items': []},
                {'rest': True},
                {'day_id': copied_days[0]['id'], 'name': 'Push next',
                 'items': [{'template_id': item['id'], 'exercise_id': eid}]},
            ])
        assert db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id'] == original
        assert [r['planned_date'] for r in prepare_schedule(db, original, today)] == [r['planned_date'] for r in before]
        with transaction(db):
            saved.activate(db, copied)
            after = prepare_schedule(db, copied, today)
        assert after[0]['planned_date'] == (today + timedelta(days=1)).isoformat()
        assert after[1]['planned_date'] == (today + timedelta(days=3)).isoformat()
        assert db.execute('SELECT split_day_id FROM sessions WHERE id=?', (session['id'],)).fetchone()[0] == day
        assert db.execute('SELECT COUNT(*) FROM template_exercises WHERE split_day_id=?', (day,)).fetchone()[0] == 1
        # Reactivating retains the previous dates in the archived queue.
        with transaction(db):
            saved.activate(db, original)
            again = prepare_schedule(db, original, today + timedelta(days=5))
        assert again[0]['planned_date'] == (today + timedelta(days=6)).isoformat()
        archived = db.execute('SELECT planned_date FROM training_calendar_entries WHERE split_id=? AND position<0', (original,)).fetchall()
        assert sorted(r[0] for r in archived) == sorted(r['planned_date'] for r in before)


def test_active_revision_keeps_in_progress_and_repeated_slots():
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        with transaction(db):
            original, day, eid = seed(db)
            session = create_session(db, day)
            old_item = saved.revision_days(db, original)[0]['items'][0]
            slot = {'day_id':day, 'name':'New push', 'items':[{'template_id':old_item['id'], 'exercise_id':eid}]}
            saved.save_revision(db, original, 'Updated', [slot, {'rest':True}, slot, {'name':'Empty', 'items':[]}])
            entries = prepare_schedule(db, original, date(2026, 12, 28))
        assert entries[0]['split_day_id'] == entries[1]['split_day_id']
        assert entries[0]['split_day_id'] != day
        assert db.execute('SELECT split_day_id FROM sessions WHERE id=?', (session['id'],)).fetchone()[0] == day
        assert len(saved.revision_days(db, original)) == 2
        assert db.execute('SELECT day_name FROM split_days WHERE id=?', (day,)).fetchone()[0] == 'Push'
        assert db.execute('SELECT COUNT(*) FROM template_exercises WHERE split_day_id=?', (day,)).fetchone()[0] == 1
        assert entries[2]['day_name'] == 'Empty'


def test_invalid_foreign_assignment_rolls_back_and_fixed_targets_require_approval():
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        with transaction(db):
            original, day, eid = seed(db)
            db.execute('UPDATE template_exercises SET fixed_sets=3 WHERE split_day_id=?', (day,))
        item = saved.revision_days(db, original)[0]['items'][0]
        slot = {'day_id':day, 'name':'Push', 'items':[{'template_id':item['id'], 'exercise_id':eid,
                'targets':{'target_sets':4,'target_reps_min':6,'target_reps_max':10}}]}
        with pytest.raises(ValueError, match='approval'), transaction(db):
            saved.save_revision(db, original, 'Changed', [slot])
        assert saved.require_split(db, original)['name'] == 'Original'
        slot['items'][0]['approve_fixed_change'] = True
        with transaction(db):
            saved.save_revision(db, original, 'Changed', [slot])
        assert saved.revision_days(db, original)[0]['items'][0]['fixed_sets'] == 4
        with pytest.raises(ValueError), transaction(db):
            saved.save_revision(db, original, 'Bad', [{'name':'Other','items':[{'exercise_id':999999}]}])


def test_http_library_actions_csrf_and_empty_workout():
    with TestClient(main.app) as client:
        page = client.get('/program/splits')
        assert page.status_code == 200 and 'Split library' in page.text
        token = client.cookies['csrf_token']
        assert client.post('/program/splits/create', data={'csrf_token':'bad','name':'No'}).status_code == 403
        response = client.post('/program/splits/create', data={'csrf_token':token,'name':'New'}, follow_redirects=False)
        split_id = int(response.headers['location'].split('=')[-1])
        assert 'data-saved-editor' in client.get(response.headers['location']).text
        with connect(main.settings.database_path) as db:
            active = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
            assert active != split_id
        for action, fields in [('library-rename', {'name':'Renamed'}), ('duplicate', {'name':'Copy'})]:
            response = client.post(f'/program/splits/{split_id}/{action}', data={'csrf_token':token,**fields}, follow_redirects=False)
            assert response.status_code == 303
        response = client.post(f'/program/splits/{split_id}/activate', data={'csrf_token':token}, follow_redirects=False)
        assert response.status_code == 303
        assert client.get('/calendar').status_code == 200
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id'] == split_id
            day = saved.revision_days(db, split_id)[0]['id']
        assert client.post('/workouts/start', data={'csrf_token':token,'split_day_id':day}, follow_redirects=False).status_code == 303
        assert client.get('/workout').status_code == 200


def test_upgrade_preserves_existing_records_without_new_schema():
    with connect(':memory:') as db:
        migrate(db, {k:v for k,v in MIGRATIONS.items() if k <= 15})
        with transaction(db):
            split = create_split(db, 'Existing', ['Day'])
            day = saved.revision_days(db, split['id'])[0]['id']
            session = create_session(db, day)
        migrate(db, MIGRATIONS)
        migrate(db, MIGRATIONS)
        assert saved.require_split(db, split['id'])['name'] == 'Existing'
        assert len(saved.revision_days(db, split['id'])) == 1
        assert db.execute('SELECT split_day_id FROM sessions WHERE id=?', (session['id'],)).fetchone()[0] == day


def test_name_only_save_does_not_reset_calendar_or_day_ids():
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        with transaction(db):
            split_id, day_id, eid = seed(db)
            before = prepare_schedule(db, split_id, date(2026, 12, 28))
            day = saved.revision_days(db, split_id)[0]
            other = saved.revision_days(db, split_id)[1]
            item = day['items'][0]
            slots = [
                {'day_id':day_id, 'name':'Push', 'items':[{
                    'template_id':item['id'], 'exercise_id':eid, 'fixed_sets':None,
                    'targets':{key:item[key] for key in ('target_sets','target_reps_min','target_reps_max')}
                }]},
                {'day_id':other['id'], 'name':'Pull', 'items':[]},
            ]
            changed = saved.save_revision(db, split_id, 'Renamed', slots)
            after = prepare_schedule(db, split_id, date(2026, 12, 28))
        assert changed is False
        assert [tuple(row) for row in before] == [tuple(row) for row in after]
        assert saved.revision_days(db, split_id)[0]['id'] == day_id


def test_current_split_overview_and_search_index():
    from app.programs.exercise_search import exercise_search_index
    from app.programs.muscles import set_muscles

    with TestClient(main.app) as client:
        with connect(main.settings.database_path) as db, transaction(db):
            active = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
            other = saved.create_saved(db, 'Inactive only')
            eid = db.execute("INSERT INTO exercises(stable_id,display_name,equipment) VALUES('search-test','Élévation','Cable')").lastrowid
            db.execute('INSERT INTO exercise_aliases(exercise_id,historical_name) VALUES(?,?)', (eid, 'Side raise'))
            set_muscles(db, eid, ['Shoulders'], ['Lateral deltoid'])
            entry = next(e for e in exercise_search_index(db) if e['id'] == eid)
            assert all(term in entry['search_text'] for term in ('Élévation', 'Cable', 'Side raise', 'Shoulders', 'Lateral deltoid'))
        page = client.get('/program/splits/overview')
        assert page.status_code == 200
        assert 'Current split' in page.text and 'Inactive only' not in page.text
        assert f'/program/splits?edit={active}' in page.text
        calendar = client.get('/calendar').text
        assert calendar.index('id="calendar-week"') < calendar.index('id="split-overview"')
        assert 'href="/program/splits/overview"' in calendar
        assert 'href="/program/splits"' in calendar and 'View all splits' in calendar
        assert 'Cycle preview' in calendar
        assert 'href="/program?library=1#library-search"' in calendar
        library = client.get('/program?library=1').text
        assert 'id="library" open' in library and 'id="library-search"' in library
        assert 'class="cycle-number"' in page.text and 'class="cycle-chevron"' in page.text
        assert 'Side raise' in client.get(f'/program/splits?edit={other}').text
