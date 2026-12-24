from dataclasses import replace
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from app.accounts import auth, preferences
from app.programs.onboarding import split_preset
from app import main
from app.database.connection import connect, transaction
from app.workouts.training import create_split


@pytest.fixture
def new_account(monkeypatch):
    with connect(main.settings.database_target) as db:
        db.execute('DELETE FROM account_preferences')
    monkeypatch.setattr(main, 'settings', replace(main.settings, cloud_mode=True,
        owner_user_id='owner', app_url='https://testserver'))
    async def verified(*args, **kwargs):
        return {'id': 'owner'}
    monkeypatch.setattr(auth, 'auth_request', verified)
    client = TestClient(main.app, base_url='https://testserver', follow_redirects=False)
    client.cookies.set(auth.ACCESS, 'verified')
    return client


def test_first_login_requires_preferences_then_remembers_them(new_account):
    client = new_account
    with connect(main.settings.database_target) as database, transaction(database):
        create_split(database, 'Existing owner split', ['Upper', 'Lower'])
    for route in ['/overview', '/history', '/progress']:
        response = client.get(route)
        assert response.status_code == 303 and response.headers['location'] == '/onboarding'
    assert client.post('/workouts/empty', data={}).headers['location'] == '/onboarding'
    page = client.get('/onboarding')
    assert page.status_code == 200
    assert 'Female model' in page.text and 'Male model' in page.text
    assert 'Build your workout split' in page.text and 'name="split_days"' in page.text
    csrf = client.cookies['csrf_token']
    payload = {'csrf_token': csrf, 'onboarding': 'true', 'diagram_model': 'female', 'display_units': 'kg'}
    assert client.post('/account/preferences', data={**payload, 'csrf_token': 'bad'}).status_code == 403
    for overrides in [{'diagram_model':'unknown'}, {'display_units':'stone'}]:
        assert client.post('/account/preferences', data={**payload, **overrides}).status_code == 422
    assert preferences.load(main.settings.database_target) is None
    response = client.post('/account/preferences', data=payload)
    assert response.headers['location'] == '/overview'
    assert preferences.load(main.settings.database_target) == {'diagram_model':'female', 'display_units':'kg'}
    with connect(main.settings.database_target) as database:
        active_split = database.execute('SELECT name FROM split_templates WHERE is_active=1').fetchone()
        assert active_split['name'] == 'Existing owner split'
    page = client.get('/overview')
    assert '/static/anatomy/female/front.webp' in page.text and '/static/anatomy/female/back.webp' in page.text
    assert '/static/anatomy/male/front.webp' not in page.text
    assert client.get('/onboarding').headers['location'] == '/overview'
    # New browser has no preference cookie; saved account settings win.
    returning = TestClient(main.app, base_url='https://testserver', follow_redirects=False)
    returning.cookies.set(auth.ACCESS, 'verified')
    assert returning.get('/overview').status_code == 200
    assert returning.cookies['display_units'] == 'kg'
    returning.get('/account')
    changed = returning.post('/account/preferences', data={'csrf_token': returning.cookies['csrf_token'], 'diagram_model':'male', 'display_units':'lb'})
    assert changed.status_code == 303
    page = returning.get('/overview')
    assert '/static/anatomy/male/front.webp' in page.text and 'female-anatomy' not in page.text


def test_first_login_split_builder_creates_custom_active_split(new_account):
    client = new_account
    with connect(main.settings.database_target) as database, transaction(database):
        create_split(database, 'Starter split', ['Push', 'Pull', 'Legs'])
    assert client.get('/onboarding').status_code == 200
    csrf = client.cookies['csrf_token']
    payload = {'csrf_token':csrf, 'onboarding':'true', 'diagram_model':'male', 'display_units':'lb'}
    invalid = client.post('/account/preferences', data={**payload, 'split_name':'Upper / lower'})
    assert invalid.status_code == 422
    assert preferences.load(main.settings.database_target) is None

    response = client.post('/account/preferences', data={
        **payload,
        'split_name':'Upper / lower',
        'split_days':'Upper A\nLower A\nUpper B\nLower B',
        'split_rest_after':'2,4',
    })
    assert response.status_code == 303 and response.headers['location'] == '/overview'
    with connect(main.settings.database_target) as database:
        split = database.execute('SELECT id,name FROM split_templates WHERE is_active=1').fetchone()
        days = database.execute('SELECT day_name FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],)).fetchall()
        starter = database.execute('SELECT id,is_active FROM split_templates WHERE name=?', ('Starter split',)).fetchone()
    assert split['name'] == 'Upper / lower'
    assert [day['day_name'] for day in days] == ['Upper A', 'Lower A', 'Upper B', 'Lower B']
    with connect(main.settings.database_target) as database:
        pattern = json.loads(database.execute(
            'SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split['id'],)
        ).fetchone()['pattern_json'])
    assert pattern[2] is None and pattern[-1] is None
    assert starter['is_active'] == 0
    with connect(main.settings.database_target) as database:
        starter_days = database.execute('SELECT day_name FROM split_days WHERE split_id=? ORDER BY day_order', (starter['id'],)).fetchall()
    assert [day['day_name'] for day in starter_days] == ['Push', 'Pull', 'Legs']


def test_onboarding_preset_prefills_only_for_matching_verified_email(new_account, monkeypatch):
    main.settings = replace(
        main.settings,
        onboarding_split_email='trainee@example.test',
        onboarding_split_name='Glutes, back and core',
        onboarding_split_days='Glutes and hammies|Back and bi|Glutes and quads|Back and bi|Abs and cardio',
        onboarding_split_rest_after='2,5',
    )
    async def verified(*args, **kwargs):
        return {'id':'owner', 'email':'trainee@example.test'}
    monkeypatch.setattr(auth, 'auth_request', verified)
    preset = split_preset(main.settings, 'trainee@example.test')
    assert preset['days'].splitlines() == [
        'Glutes and hammies', 'Back and bi', 'Glutes and quads', 'Back and bi', 'Abs and cardio',
    ]
    assert preset['rest_after'] == '2,5' and preset['diagram_model'] == 'female'
    assert split_preset(main.settings, 'another@example.test') is None
    page = new_account.get('/onboarding')
    assert page.status_code == 200
    assert 'name="diagram_model" value="female" required checked' in page.text
    assert 'value="Glutes, back and core"' in page.text
    assert 'value="2,5"' in page.text
    response = new_account.post('/account/preferences', data={
        'csrf_token':new_account.cookies['csrf_token'], 'onboarding':'true',
        'diagram_model':'female', 'display_units':'lb',
        'split_name':preset['name'], 'split_days':preset['days'],
        'split_rest_after':preset['rest_after'],
    })
    assert response.status_code == 303
    with connect(main.settings.database_target) as database:
        split = database.execute(
            'SELECT id,name FROM split_templates WHERE is_active=1 ORDER BY id DESC LIMIT 1'
        ).fetchone()
        days = database.execute(
            'SELECT id,day_name FROM split_days WHERE split_id=? ORDER BY day_order', (split['id'],)
        ).fetchall()
        pattern = json.loads(database.execute(
            'SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split['id'],)
        ).fetchone()['pattern_json'])
    assert split['name'] == preset['name']
    assert [day['day_name'] for day in days] == preset['days'].splitlines()
    assert [pattern[0], pattern[1], pattern[3], pattern[4], pattern[5]] == [day['id'] for day in days]
    assert pattern[2] is pattern[6] is None


def test_female_overlay_paths_match_supplied_geometry_and_centering():
    root = Path(__file__).resolve().parents[2] / 'app'
    data = json.loads((root / 'static/anatomy/female/regions.json').read_text())
    total = 0
    for view in ('front', 'back'):
        source = (root / f'templates/anatomy/female/{view}.html').read_text()
        svg = ET.fromstring(source[source.index('<svg'):])
        assert svg.attrib['viewBox'] == '0 0 360 480'
        assert f'/static/anatomy/female/{view}.webp' in source
        paths = svg.findall('.//{http://www.w3.org/2000/svg}path')
        total += len(paths)
        assert all(path.attrib.get('transform') for path in paths)
        assert 'data-muscle="side_delts"' in source
    assert total == 56
    assert data['front']['mirrorAxisX'] == data['back']['mirrorAxisX'] == 180
