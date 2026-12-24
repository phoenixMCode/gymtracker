import json
from datetime import date

from fastapi.testclient import TestClient

from app import main
from app.analytics.workouts import training_snapshot
from app.database.connection import connect, transaction
from app.programs.muscle_catalog import (
    MUSCLE_TO_GROUP,
    NAME_PROFILES,
    PROFILES,
    apply_catalog,
    save_roles,
)
from app.programs.muscles import muscle_map, recommend_substitutions
from app.workouts.training import add_exercise, get_or_create_session, list_exercises, log_set


def test_extra_exercise_is_session_only_and_survives_resume():
    with TestClient(main.app) as client:
        client.get('/workout')
        token=client.cookies['csrf_token']
        with connect(main.settings.database_path) as db, transaction(db):
            extra=add_exercise(db,'Cable Crunch','lb')['id']
            day=db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()[0]
            split_before=[tuple(r) for r in db.execute('SELECT * FROM template_exercises')]
        started = client.post(
            '/workouts/start',
            data={'csrf_token': token, 'split_day_id': day},
            follow_redirects=False,
        )
        assert started.status_code == 303
        with connect(main.settings.database_path) as db:
            session_id=db.execute('SELECT id FROM sessions').fetchone()[0]
        url=f'/sessions/{session_id}/exercises'
        assert client.post(url,data={'csrf_token':'bad','exercise_id':extra}).status_code==403
        for _ in range(2):
            response=client.post(url,data={'csrf_token':token,'exercise_id':extra})
            assert response.status_code==200 and f'data-exercise-card data-exercise-id="{extra}"' in response.text
            assert 'data-extra="true"' in response.text
        client.post('/sets',data=dict(csrf_token=token,session_id=session_id,exercise_id=extra,reps=10,load=50,units='lb',idempotency_key='extra-set'))
        client.post(f'/sessions/{session_id}/complete',data={'csrf_token':token})
        assert client.post(url,data={'csrf_token':token,'exercise_id':extra}).status_code==422
        # Starting the next workout does not inherit extra membership.
        started = client.post(
            '/workouts/start',
            data={'csrf_token': token, 'split_day_id': day},
            follow_redirects=False,
        )
        html=client.get(started.headers['location']).text
        assert f'data-exercise-card data-exercise-id="{extra}"' not in html
        client.post(f'/sessions/{session_id}/reopen',data={'csrf_token':token})
        assert 'data-extra="true"' in client.get(f'/?session_id={session_id}').text
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT COUNT(*) FROM session_exercises').fetchone()[0]==1
            assert split_before==[tuple(r) for r in db.execute('SELECT * FROM template_exercises')]
            assert db.execute('SELECT session_id FROM performed_sets WHERE exercise_id=?',(extra,)).fetchone()[0]==session_id


def test_extra_rejects_archived_unknown_and_unnamed_exercises():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db, transaction(db):
            session=get_or_create_session(db,None)
            archived=add_exercise(db,'Torture Row')['id']
            db.execute("UPDATE exercises SET archived_at='now' WHERE id=?",(archived,))
            unnamed=add_exercise(db,'[Enter Exercise Name]')['id']
        for eid in [archived,unnamed,99999]:
            assert client.post(f"/sessions/{session['id']}/exercises",data={'csrf_token':client.cookies['csrf_token'],'exercise_id':eid}).status_code==422
        with connect(main.settings.database_path) as db:
            assert archived not in [e['id'] for e in list_exercises(db)]
            assert db.execute('SELECT COUNT(*) FROM session_exercises').fetchone()[0]==0


def test_catalog_is_complete_for_registered_names_and_preserves_workouts():
    with connect(main.settings.database_path) as db, transaction(db):
        for name in NAME_PROFILES: add_exercise(db,name)
        unnamed=add_exercise(db,'[Enter Exercise Name]')['id']
        report=apply_catalog(db)
        assert len(report['tagged'])==len(NAME_PROFILES)
        assert len(report['needs_name'])==1 and not report['unmatched']
        tags=muscle_map(db)
        assert unnamed not in tags
        for profile in PROFILES.values():
            assert all(m.casefold() in MUSCLE_TO_GROUP for m in profile['primary']+profile['secondary'])
        assert not {'Legs','Back','Shoulders','Hinge patterns','Squat patterns'} & {tag for entry in tags.values() for tag in entry['group']}
        assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==0
        assert not db.execute('PRAGMA foreign_key_check').fetchall()


def test_primary_counts_do_not_double_credit_secondary_muscles():
    with connect(main.settings.database_path) as db, transaction(db):
        press=add_exercise(db,'Bench Press')['id']
        extension=add_exercise(db,'Triceps Extension')['id']
        apply_catalog(db)
        session=get_or_create_session(db,None)
        db.execute("UPDATE sessions SET workout_date='2026-11-28' WHERE id=?",(session['id'],))
        log_set(db,session['id'],press,5,100,'lb','press')
        log_set(db,session['id'],extension,10,30,'lb','extension')
        result=training_snapshot(db,date(2026,11,28))
        groups={m['name']:m for m in result['muscles']}
        assert groups['Chest']['total']==1
        assert groups['Triceps']['total']==1 and groups['Triceps']['supporting']==1
        assert groups['Front delts']['total']==0 and groups['Front delts']['supporting']==1
        assert not groups['Front delts']['targeted']
        assert not {'Back','Shoulders','Legs (unspecified)'} & groups.keys()
        assert result['unreviewed_roles']==0


def test_substitutions_use_primary_targets_and_role_edits_refresh_tags():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db, transaction(db):
            bench=add_exercise(db,'Test bench')['id']
            triceps=add_exercise(db,'Test triceps')['id']
            save_roles(db,bench,['Pectoralis major (sternal fibers)'],['Triceps brachii (long head)'])
            save_roles(db,triceps,['Triceps brachii (long head)'],[])
            assert triceps not in [r['id'] for r in recommend_substitutions(db,bench)]
        response=client.post(f'/program/exercises/{bench}/muscles',data={'csrf_token':client.cookies['csrf_token'],'primary_muscles':'Anterior deltoid','supporting_muscles':'Triceps brachii (long head)'})
        assert response.status_code==200
        with connect(main.settings.database_path) as db:
            assert set(muscle_map(db)[bench]['group'])=={'Front delts','Triceps'}
            assert json.loads(db.execute('SELECT primary_muscles FROM exercise_details WHERE exercise_id=?',(bench,)).fetchone()[0])==['Anterior deltoid']
