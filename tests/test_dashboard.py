from datetime import date
import json
from fastapi.testclient import TestClient
import pytest

import app.main as main
from app.analytics import exercise_chart, training_snapshot, weekly_review
from app.database import connect, transaction
from app.muscles import set_muscles
from app.training import add_exercise, get_or_create_session, log_set, record_set_effort


def add_logged(db, name, day, reps=5, load=100, units='lb', kind='work'):
    exercise = db.execute('SELECT * FROM exercises WHERE display_name=?',(name,)).fetchone()
    if not exercise: exercise = add_exercise(db,name,'lb')
    session = get_or_create_session(db,None)
    db.execute('UPDATE sessions SET workout_date=? WHERE id=?',(day,session['id']))
    row, _ = log_set(db,session['id'],exercise['id'],reps,load,units,f'{name}-{day}-{kind}',kind)
    db.execute("UPDATE sessions SET status='completed' WHERE id=?",(session['id'],))
    return exercise['id'],row['id'],session['id']


def test_charts_convert_units_filter_sets_and_group_by_workout_date():
    with connect(main.settings.database_path) as db, transaction(db):
        eid, _, _ = add_logged(db,'Bench','2026-11-20',load=100,units='kg')
        add_logged(db,'Bench','2026-11-21',load=220.462262,units='lb')
        add_logged(db,'Bench','2026-11-21',load=999,kind='warmup')
        _, deleted, _ = add_logged(db,'Bench','2026-11-22',load=999)
        db.execute('UPDATE performed_sets SET deleted_at=? WHERE id=?',('now',deleted))
        add_logged(db,'Bench','2026-12-01',load=999)
        chart = exercise_chart(db,eid,units='kg',today=date(2026,11,28))
        assert len(chart['points']) == 2
        assert chart['points'][0]['value'] == pytest.approx(chart['points'][1]['value'],abs=.01)
        assert chart['points'][0]['date']=='2026-11-20'
        assert exercise_chart(db,eid,'sets',today=date(2026,11,28))['points'][1]['value']==1
        assert exercise_chart(db,eid,'volume','kg',today=date(2026,11,28))['points'][0]['value']==500
        assert exercise_chart(db,eid,'reps',today=date(2026,11,28))['points'][0]['value']==5
        assert exercise_chart(db,eid,'load','kg',today=date(2026,11,28))['points'][0]['value']==100
        with pytest.raises(ValueError): exercise_chart(db,eid,'nonsense')


def test_volume_coverage_deduplicates_tags_and_exposes_missing_data():
    with connect(main.settings.database_path) as db, transaction(db):
        eid,_,_=add_logged(db,'Press','2026-11-15')
        set_muscles(db,eid,['Chest'],['Chest','Mid Chest'])
        add_logged(db,'Press','2026-11-22',kind='drop')
        add_logged(db,'Press','2026-11-28',kind='warmup')
        add_logged(db,'Unknown','2026-11-28',load=None)
        result = training_snapshot(db,date(2026,11,28))
        chest = next(m for m in result['muscles'] if m['name']=='Chest')
        assert chest == {'name':'Chest','previous':1,'recent':1,'total':2,'supporting':0,'targeted':True}
        assert result['sets']==3 and result['sessions']==3
        assert result['untagged']==['Unknown'] and result['unknown_load']==1
        assert len(result['daily'])==14


def test_weekly_review_cached_rollover_and_correction():
    with connect(main.settings.database_path) as db, transaction(db):
        _,_,sid=add_logged(db,'Bench','2026-11-25')
        first=weekly_review(db,date(2026,11,28))
        assert first['week']=='2026-11-23' and first['next_due']=='2026-11-30'
        assert weekly_review(db,date(2026,11,29))==first
        assert db.execute('SELECT COUNT(*) FROM weekly_reviews').fetchone()[0]==1
        db.execute('DELETE FROM sessions WHERE id=?',(sid,))
        corrected=weekly_review(db,date(2026,11,29))
        assert corrected['headline']=='Build a baseline this week'
        assert corrected['as_of']=='2026-11-28'
        assert weekly_review(db,date(2026,11,30))['week']=='2026-11-30'
        assert db.execute('SELECT COUNT(*) FROM weekly_reviews').fetchone()[0]==2


def test_new_screens_and_set_attachment_validation():
    with TestClient(main.app) as client:
        client.get('/workout')
        token=client.cookies['csrf_token']
        with connect(main.settings.database_path) as db, transaction(db):
            eid,set_id,sid=add_logged(db,'Bench',main.local_today().isoformat())
            set_muscles(db, eid, ['Chest'], [])
        for url in ['/overview','/progress',f'/progress?exercise_id={eid}','/videos','/coaching','/history']:
            response=client.get(url)
            assert response.status_code==200
            assert 'workout-tab' in response.text
        overview=client.get('/overview').text
        assert 'data-muscle-recency=' not in overview
        assert 'aria-busy="true"' in overview
        assert 'id="overview-heavy-content"' in overview
        assert 'id="overview-stats"' not in overview
        heavy=client.get('/overview/heavy').text
        assert 'id="overview-heavy-content"' in heavy
        assert 'data-muscle-recency=' in heavy
        assert '&#34;color&#34;: &#34;#2eae68&#34;' in heavy
        assert 'id="overview-stats"' not in heavy
        progress_stats=client.get('/progress/stats')
        assert progress_stats.status_code == 200
        assert 'id="overview-stats"' in progress_stats.text
        assert 'data-overview-slide="Training consistency"' in progress_stats.text
        assert 'data-overview-slide="Muscle volume"' in progress_stats.text
        assert 'data-overview-slide="Recent win"' in progress_stats.text
        assert progress_stats.text.index('data-overview-slide="Training consistency"') < progress_stats.text.index('data-overview-slide="Muscle volume"')
        assert 'Slide 1 of' not in heavy
        assert 'class="overview-deck-status visually-hidden"' in progress_stats.text
        assert '<details class="muscle-volume-categories">' in progress_stats.text
        assert '<summary>Muscle groups</summary>' in progress_stats.text
        assert '<details class="overview-slide-explanation">' in progress_stats.text
        assert 'data-collapse-readout="true"' in progress_stats.text
        assert 'class="overview-slide-explanation" open' not in progress_stats.text
        assert 'class="muscle-volume-categories" open' not in progress_stats.text
        assert 'data-overview-previous' in progress_stats.text and 'data-overview-next' in progress_stats.text
        assert 'aria-label="Previous statistic"' in progress_stats.text and 'aria-label="Next statistic"' in progress_stats.text
        assert 'data-overview-toggle' not in progress_stats.text and 'data-overview-slide-button' not in progress_stats.text
        assert 'automatic slide rotation' not in progress_stats.text.lower()
        assert 'id="weekly-review"' in heavy
        overview_nav=overview.split('<nav class="tabs"',1)[1].split('</nav>',1)[0]
        assert overview_nav.index('href="/overview"') < overview_nav.index('href="/progress"') < overview_nav.index('href="/workout"') < overview_nav.index('href="/calendar"') < overview_nav.index('href="/account"')
        assert 'Open workout calendar' in heavy
        assert client.get(f'/progress?exercise_id={eid}&metric=bad').status_code==422
        files={'file':('clip.mp4',b'fake-video','video/mp4')}
        assert client.post('/videos',data={'csrf_token':token},files=files).status_code==422
        assert client.post('/videos',data={'csrf_token':token,'set_id':9999},files=files).status_code==404
        assert client.post('/videos',data={'csrf_token':'bad','set_id':set_id},files=files).status_code==403
        response=client.post('/videos',data={'csrf_token':token,'set_id':set_id},files=files)
        assert response.status_code==200 and 'Bench' in response.text
        with connect(main.settings.database_path) as db:
            video=dict(db.execute('SELECT * FROM videos').fetchone())
            assert video['set_id']==set_id and video['session_id']==sid
            assert json.loads(video['set_snapshot'])['id']==set_id
        client.post(f'/sessions/{sid}/delete',data={'csrf_token':token,'confirm_delete':'true'})
        html=client.get('/videos').text
        assert 'Original set removed' in html and 'Bench' in html
        assert client.get(f"/videos/{video['id']}/file").content==b'fake-video'


def test_account_includes_refresh_action_and_app_version():
    with TestClient(main.app) as client:
        response = client.get('/account')
    assert response.status_code == 200
    assert 'data-refresh-app' in response.text
    assert 'Gym Tracker &#183; v2.8' in response.text


def test_progress_search_omits_blank_and_placeholder_exercises():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db, transaction(db):
            named_id, _, _ = add_logged(db, 'Searchable bench row', '2026-11-25')
            blank_id, _, _ = add_logged(db, '', '2026-11-26')
            placeholder_id, _, _ = add_logged(db, '[Enter Exercise Name]', '2026-11-27')

        overview = client.get('/progress')
        assert overview.status_code == 200
        assert 'Find an exercise' in overview.text
        assert 'data-exercise-search' in overview.text
        assert 'Searchable bench row' in overview.text
        assert '[Enter Exercise Name]' not in overview.text
        assert f'value="{blank_id}"' not in overview.text
        assert f'value="{placeholder_id}"' not in overview.text
        assert client.get(f'/progress?exercise_id={blank_id}').status_code == 404
        assert client.get(f'/progress?exercise_id={placeholder_id}').status_code == 404
        selected = client.get(f'/progress?exercise_id={named_id}')
        assert selected.status_code == 200
        assert 'Find an exercise' in selected.text
        assert 'data-exercise-search' in selected.text


def test_exercise_search_controls_cover_workout_program_and_coaching_pickers():
    with TestClient(main.app) as client:
        client.get('/workout')
        with connect(main.settings.database_path) as db:
            day_id = db.execute('SELECT id FROM split_days ORDER BY day_order LIMIT 1').fetchone()['id']

        started = client.post(
            '/workouts/start',
            data={'csrf_token': client.cookies['csrf_token'], 'split_day_id': day_id},
            follow_redirects=False,
        )
        today = client.get(started.headers['location']).text
        program = client.get('/program').text
        coaching = client.get('/coaching').text

        assert 'id="extra-exercise-search"' in today
        assert 'aria-controls="template_exercise"' in program
        assert 'aria-controls="coaching-proposal-exercise"' in coaching
        assert 'aria-controls="coaching-chat-exercise"' in coaching


def test_proposals_show_readable_targets_and_save_does_not_apply_changes():
    with TestClient(main.app) as client:
        client.get('/workout')
        token=client.cookies['csrf_token']
        with connect(main.settings.database_path) as db, transaction(db):
            eid,_,_=add_logged(db,'Bench','2026-11-25')
        response=client.post('/coaching/propose',data={'csrf_token':token,'exercise_id':eid})
        assert response.status_code==200 and 'Save suggestion' in response.text
        assert '<code>' not in response.text and 'Keep the current load' in response.text
        with connect(main.settings.database_path) as db:
            proposal=db.execute('SELECT id FROM coaching_proposals').fetchone()[0]
            before=[tuple(r) for r in db.execute('SELECT * FROM template_exercises')]
        client.post(f'/coaching/{proposal}/accept',data={'csrf_token':token})
        client.post(f'/coaching/{proposal}/decline',data={'csrf_token':token})
        with connect(main.settings.database_path) as db:
            assert db.execute('SELECT validation_state FROM coaching_proposals WHERE id=?',(proposal,)).fetchone()[0]=='accepted'
            assert before==[tuple(r) for r in db.execute('SELECT * FROM template_exercises')]
