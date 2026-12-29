from test_notion_muscles import export_fixture

from app.database.connection import connect, migrate
from app.integrations.notion_import import import_zip
from app.integrations.merge_exercises import merge_duplicates
from app.programs.muscles import muscle_map, set_muscles
from app.database.schema import MIGRATIONS
from app.workouts.training import add_exercise, get_or_create_session, log_set


def test_merge_preserves_sets_tags_and_keeps_variations():
    with connect(':memory:') as db:
        migrate(db,MIGRATIONS)
        a=add_exercise(db,'Barbell Squat','lb')['id']
        b=add_exercise(db,' BB Squat ','lb')['id']
        distinct=add_exercise(db,'Smith Machine Squat','lb')['id']
        session=get_or_create_session(db,None)
        logged,_=log_set(db,session['id'],b,5,100,'lb','keep-set')
        set_muscles(db,a,['Legs'],['Quad'])
        set_muscles(db,b,['Legs'],['Glute'])
        assert len(merge_duplicates(db))==1
        row=db.execute('SELECT * FROM performed_sets WHERE id=?',(logged['id'],)).fetchone()
        assert row['exercise_id']==a and row['reps']==5 and row['load']==100
        assert set(muscle_map(db)[a]['focus'])=={'Quadriceps','Glutes'}
        assert db.execute('SELECT 1 FROM exercises WHERE id=?',(distinct,)).fetchone()
        assert merge_duplicates(db)==[]
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_reimport_does_not_restore_merged_exercises(tmp_path):
    archive=export_fixture(tmp_path)
    database=tmp_path/'merged.sqlite3'
    import_zip(archive,database,apply=True,unit='lb')
    with connect(database) as db:
        original=db.execute('SELECT id FROM exercises').fetchone()[0]
        # Create a preferred canonical name with a smaller ID to exercise source mapping.
        db.execute("INSERT INTO exercises(id,stable_id,display_name,units) VALUES (0,'canonical','Squat','lb')")
        assert len(merge_duplicates(db))==1
        assert db.execute('SELECT exercise_id FROM exercise_source_pages').fetchone()[0]==0
        assert db.execute('SELECT DISTINCT exercise_id FROM notion_history').fetchone()[0]==0
    result=import_zip(archive,database,apply=True,unit='lb')
    assert result['exercises']==0 and result['sets']==0
    with connect(database) as db:
        assert db.execute('SELECT COUNT(*) FROM exercises').fetchone()[0]==1
