import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import main
from app.database.connection import connect, migrate, transaction
from app.integrations.notion_import import import_zip
from app.programs.muscles import recommend_substitutions, set_muscles
from app.database.schema import MIGRATIONS
from app.workouts.training import add_exercise


def export_fixture(tmp_path):
    page = '11111111-1111-1111-1111-111111111111'
    data = {'pages':[{'id':page,'title':'Squat','text':'Original notes <script>bad()</script>'}],
        'sources':[{'id':'exercises','title':'All Exercises','parents':[], 'rows':[
            {'Name':'Squat','url':page,'Muscle Group':'["Legs"]','Focus':'["Quad","Glute"]'}]},
            {'id':'history','title':'Progress','parents':[page],'rows':[
                {'url':'set-1','Date':'2026-01-02T12:00:00Z','Reps':'5','Weight':'100'},
                {'url':'set-2','Date':'2026-01-02T12:05:00Z','Reps':'7(5-0-1)','Weight':'BW'},
                {'url':'set-3','Date':'2026-01-02T12:10:00Z','Reps':'8','Weight':'0'}]}],
        'extraction_notes':{'attachmentsDownloaded':[]}}
    path = tmp_path / 'export.zip'
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('notion_workout_export.json',json.dumps(data))
    return path


def test_import_preserves_originals_unknowns_and_is_repeatable(tmp_path):
    archive = export_fixture(tmp_path)
    database = tmp_path / 'workout.sqlite3'
    preview = import_zip(archive,database,unit='lb')
    assert not database.exists()
    first = import_zip(archive,database,apply=True,unit='lb')
    second = import_zip(archive,database,apply=True,unit='lb')
    assert preview['sets'] == first['sets'] == 3
    assert second['sets'] == second['exercises'] == 0
    assert second['already_present'] == 4
    with connect(database) as db:
        rows = db.execute('SELECT * FROM notion_history ORDER BY source_key').fetchall()
        assert rows[0]['load'] == 100 and rows[0]['units'] == 'lb'
        assert rows[1]['reps'] is None and rows[1]['load'] is None
        assert rows[1]['original_reps'] == '7(5-0-1)'
        assert rows[2]['load'] == 0
        assert db.execute('SELECT COUNT(*) FROM performed_sets').fetchone()[0] == 0
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []


def test_import_rolls_back_rows_on_invalid_tag(tmp_path):
    path = export_fixture(tmp_path)
    with zipfile.ZipFile(path) as z:
        data=json.loads(z.read('notion_workout_export.json'))
    data['sources'][0]['rows'][0]['Focus']=json.dumps(['x'*81])
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('notion_workout_export.json',json.dumps(data))
    database=tmp_path/'rollback.sqlite3'
    with pytest.raises(ValueError):
        import_zip(path,database,apply=True,unit='lb')
    with connect(database) as db:
        assert db.execute('SELECT COUNT(*) FROM exercises').fetchone()[0] == 0
        assert db.execute('SELECT COUNT(*) FROM notion_batches').fetchone()[0] == 0


def test_substitutions_prioritize_focus_and_exclude_self_unrelated(tmp_path):
    with connect(':memory:') as db:
        migrate(db,MIGRATIONS)
        ids=[]
        with transaction(db):
            for name,focus in [('Squat',['Quad','Glute']),('Leg press',['Quad','Glute']),('Calf raise',['Calf']),('Leg extension',['Quad'])]:
                eid=add_exercise(db,name,'lb')['id']; ids.append(eid)
                set_muscles(db,eid,['Legs'],focus)
        matches=recommend_substitutions(db,ids[0])
        assert [m['name'] for m in matches] == ['Leg press','Leg extension']
        assert matches[0]['shared_focus'] == ['Glutes','Quadriceps']


def test_program_tags_csrf_and_import_page(tmp_path):
    with TestClient(main.app) as client:
        assert client.get('/program').status_code == 200
        payload={'name':'Cable row','units':'lb','muscle_groups':'Back','focus':'Lats','equipment':'Cable'}
        assert client.post('/program/exercises',data={**payload,'csrf_token':'invalid'}).status_code == 403
        payload['csrf_token']=client.cookies.get('csrf_token')
        assert client.post('/program/exercises',data=payload).status_code == 200
        with connect(main.settings.database_path) as db:
            eid=db.execute('SELECT id FROM exercises WHERE display_name=?',('Cable row',)).fetchone()[0]
            assert db.execute('SELECT COUNT(*) FROM exercise_muscles WHERE exercise_id=?',(eid,)).fetchone()[0] == 2
        matches=client.get(f'/exercises/{eid}/substitutions').json()
        assert all(m['id'] != eid for m in matches)
        assert any(m['name']=='Chest-supported machine row' for m in matches)
        assert client.get('/imports?exercise_id=').status_code == 200
        assert client.get('/imports/source?key=missing').status_code == 404


def test_upgrade_preserves_existing_sets(tmp_path):
    from app.workouts.training import get_or_create_session, log_set
    with connect(':memory:') as db:
        migrate(db,{k:v for k,v in MIGRATIONS.items() if k<5})
        exercise=add_exercise(db,'Existing','lb')
        session=get_or_create_session(db,None)
        logged,_=log_set(db,session['id'],exercise['id'],5,100,'lb','original')
        before=dict(logged)
        migrate(db,MIGRATIONS)
        assert dict(db.execute('SELECT * FROM performed_sets WHERE id=?',(logged['id'],)).fetchone()) == before
