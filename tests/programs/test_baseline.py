import json

import pytest

from app.programs.baseline import (
    DAYS,
    active_split_plan,
    day_items,
    install_baseline,
    program_context,
)
from app.database.connection import connect, migrate, transaction
from app.integrations.ollama import validate_proposal
from app.database.schema import MIGRATIONS
from app.workouts.training import edit_template_exercise, list_active_splits


def test_baseline_order_fixed_targets_and_repeat_install():
    with connect(':memory:') as db:
        migrate(db,MIGRATIONS)
        with transaction(db): sid=install_baseline(db)
        with transaction(db): assert install_baseline(db)==sid
        statements=[]
        db.set_trace_callback(statements.append)
        context=program_context(db)
        select_statements=[statement for statement in statements if statement.lstrip().upper().startswith('SELECT')]
        assert len(select_statements)==1
        plans=active_split_plan(db)
        assert len(plans)==4
        for plan,day in zip(plans,list_active_splits(db)):
            assert plan['day']==dict(day)
            assert plan['exercises']==[dict(item) for item in day_items(db,day['day_id'])]
        assert [d['name'] for d in context['days']]==[d[0] for d in DAYS]
        assert [len(d['exercises']) for d in context['days']]==[6,5,6,5]
        for actual,(_,expected) in zip(context['days'],DAYS):
            assert [e['label'] for e in actual['exercises']]==[e[0] for e in expected]
        rows=db.execute('SELECT * FROM template_exercises').fetchall()
        assert len(rows)==22
        assert sorted(r['fixed_sets'] for r in rows if r['fixed_sets'])==[1,1,2]
        assert all(r['target_sets'] is None for r in rows if r['fixed_sets'] is None)
        assert all(r['target_reps_min'] is None and r['target_reps_max'] is None for r in rows)
        row=db.execute("SELECT * FROM exercises WHERE stable_id='chest_supported_machine_row'").fetchone()
        assert row['equipment']=='Machine'
        details=db.execute('SELECT * FROM exercise_details WHERE exercise_id=?',(row['id'],)).fetchone()
        assert json.loads(details['primary_muscles'])==['Lats','Rhomboids','Middle trapezius']
        fixed=next(r for r in rows if r['fixed_sets']==1)
        with pytest.raises(ValueError):edit_template_exercise(db,fixed['id'],3,None,None)
        edit_template_exercise(db,fixed['id'],3,None,None,True)
        assert db.execute('SELECT fixed_sets FROM template_exercises WHERE id=?',(fixed['id'],)).fetchone()[0]==3
        assert not db.execute('PRAGMA foreign_key_check').fetchall()


def test_olympic_proposal_cannot_target_failure():
    proposal={'weight_delta':0,'reps':3,'rpe':10,'reasoning':'Failure'}
    with pytest.raises(ValueError):validate_proposal(proposal,{'exercise_classifications':['Explosive power']})
