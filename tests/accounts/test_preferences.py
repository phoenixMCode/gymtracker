from dataclasses import replace
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from app.accounts import auth, preferences
from app import main
from app.database.connection import connect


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
    for route in ['/overview', '/history', '/progress']:
        response = client.get(route)
        assert response.status_code == 303 and response.headers['location'] == '/onboarding'
    assert client.post('/workouts/empty', data={}).headers['location'] == '/onboarding'
    page = client.get('/onboarding')
    assert page.status_code == 200
    assert 'Female model' in page.text and 'Male model' in page.text
    csrf = client.cookies['csrf_token']
    payload = {'csrf_token': csrf, 'onboarding': 'true', 'diagram_model': 'female', 'display_units': 'kg'}
    assert client.post('/account/preferences', data={**payload, 'csrf_token': 'bad'}).status_code == 403
    for overrides in [{'diagram_model':'unknown'}, {'display_units':'stone'}]:
        assert client.post('/account/preferences', data={**payload, **overrides}).status_code == 422
    assert preferences.load(main.settings.database_target) is None
    response = client.post('/account/preferences', data=payload)
    assert response.headers['location'] == '/overview'
    assert preferences.load(main.settings.database_target) == {'diagram_model':'female', 'display_units':'kg'}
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
