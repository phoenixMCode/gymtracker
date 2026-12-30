from dataclasses import replace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.accounts import auth
from app import main
from app.accounts.config import get_settings, validate_configuration


@pytest.fixture
def cloud_client(monkeypatch):
    monkeypatch.setattr(main, 'settings', replace(main.settings, cloud_mode=True,
        app_url='https://testserver', supabase_url='https://example.supabase.co',
        supabase_key='publishable-test', owner_user_id='owner'))
    # No lifespan: auth tests deliberately use only the fixture's disposable SQLite.
    return TestClient(main.app, base_url='https://testserver', follow_redirects=False)


def test_cloud_requires_postgres_and_auth_configuration():
    with pytest.raises(ValueError, match='DATABASE_URL'):
        validate_configuration(replace(main.settings, cloud_mode=True))


def test_vercel_preview_uses_generated_https_origin_when_app_url_is_unset(monkeypatch):
    monkeypatch.delenv('APP_URL', raising=False)
    monkeypatch.setenv('VERCEL_URL', 'gymtracker-git-feature-example.vercel.app')
    assert get_settings().app_url == 'https://gymtracker-git-feature-example.vercel.app'

    configured = replace(main.settings, cloud_mode=True,
        database_url='postgresql://example/db?sslmode=require',
        supabase_url='https://example.supabase.co', supabase_key='publishable',
        owner_user_id='11111111-1111-4111-8111-111111111111', app_url=get_settings().app_url)
    validate_configuration(configured)
    with pytest.raises(ValueError, match='sslmode'):
        validate_configuration(replace(configured, database_url='postgresql://example/db'))
    with pytest.raises(ValueError, match='OWNER_USER_ID'):
        validate_configuration(replace(configured, owner_user_id=''))


def test_explicit_app_url_overrides_vercel_preview_host(monkeypatch):
    monkeypatch.setenv('APP_URL', 'https://gymtracker.example.com/')
    monkeypatch.setenv('VERCEL_URL', 'gymtracker-preview.vercel.app')
    assert get_settings().app_url == 'https://gymtracker.example.com'


def test_all_private_routes_require_login(cloud_client):
    for path in ['/', '/overview', '/overview/heavy', '/history', '/export/workout-history', '/videos/1/file', '/coaching/chat']:
        result = cloud_client.get(path)
        assert result.status_code == 303 and result.headers['location'] == '/login'
        assert result.headers['cache-control'] == 'no-store'
        assert result.headers['x-content-type-options'] == 'nosniff'
        assert result.headers['x-frame-options'] == 'DENY'
        assert result.headers['referrer-policy'] == 'same-origin'
        assert result.headers['strict-transport-security'] == 'max-age=31536000'
    assert cloud_client.get('/health').status_code == 200
    assert cloud_client.post('/body-weight', data={'weight': 80}).status_code == 303
    for path in ['/workouts/start', '/workouts/empty', '/sets', '/sets/edit', '/sets/delete']:
        response = cloud_client.post(path, data={})
        assert response.status_code == 303 and response.headers['location'] == '/login'


def test_only_currently_versioned_static_assets_get_immutable_cache(cloud_client):
    versioned = cloud_client.get(f'/static/app.css?v={main.ASSET_VERSION}')
    assert versioned.status_code == 200
    assert versioned.headers['cache-control'] == 'public, max-age=31536000, immutable'

    stale = cloud_client.get('/static/app.css?v=stale')
    assert stale.status_code == 200
    assert stale.headers['cache-control'] == 'no-cache'


def test_login_owner_only_secure_cookies_and_csrf(cloud_client, monkeypatch):
    async def denied(*args, **kwargs):
        return {'access_token': 'access', 'refresh_token': 'refresh', 'user': {'id': 'someone-else'}}
    monkeypatch.setattr(auth, 'auth_request', denied)
    cloud_client.get('/login')
    token = cloud_client.cookies['csrf_token']
    data = {'email': 'owner@example.com', 'password': 'test', 'csrf_token': token}
    assert cloud_client.post('/login', data={**data, 'csrf_token': 'wrong'}).status_code == 403
    assert cloud_client.post('/login', data=data).status_code == 401
    assert auth.ACCESS not in cloud_client.cookies
    async def allowed(*args, **kwargs):
        return {'access_token': 'access', 'refresh_token': 'refresh', 'user': {'id': 'owner'}}
    monkeypatch.setattr(auth, 'auth_request', allowed)
    response = cloud_client.post('/login', data=data)
    assert response.status_code == 303
    assert cloud_client.cookies['csrf_token'] != token
    for cookie in response.headers.get_list('set-cookie'):
        assert 'HttpOnly' in cookie and 'Secure' in cookie and 'SameSite=strict' in cookie


def test_refresh_logout_and_untrusted_origin(cloud_client, monkeypatch):
    calls = []
    async def fake(settings, method, path, **kwargs):
        calls.append(path)
        if path == 'user':
            return None
        if path.startswith('token'):
            return {'access_token': 'new', 'refresh_token': 'new-refresh', 'user': {'id': 'owner'}}
        return {}
    monkeypatch.setattr(auth, 'auth_request', fake)
    cloud_client.cookies.set(auth.ACCESS, 'expired')
    cloud_client.cookies.set(auth.REFRESH, 'old-refresh')
    cloud_client.cookies.set('csrf_token', 'csrf')
    response = cloud_client.get('/history')
    assert response.status_code == 200
    assert 'token?grant_type=refresh_token' in calls
    assert cloud_client.post('/logout', data={'csrf_token': 'csrf'}, headers={'Origin': 'https://evil.example'}).status_code == 403
    response = cloud_client.post('/logout', data={'csrf_token': 'csrf'})
    assert response.status_code == 303
    assert all('Max-Age=0' in c for c in response.headers.get_list('set-cookie'))


def test_auth_outage_fails_closed(cloud_client, monkeypatch):
    async def unavailable(*args, **kwargs):
        raise HTTPException(503, 'Sign-in temporarily unavailable')
    monkeypatch.setattr(auth, 'auth_request', unavailable)
    cloud_client.cookies.set(auth.ACCESS, 'token')
    assert cloud_client.get('/history').status_code == 503


@pytest.mark.parametrize('expired', [False, True])
def test_returning_owner_skips_login_and_refreshes_when_needed(cloud_client, monkeypatch, expired):
    async def fake(settings, method, path, **kwargs):
        if path == 'user':
            return None if expired else {'id': 'owner'}
        assert path == 'token?grant_type=refresh_token'
        return {'access_token':'renewed', 'refresh_token':'renewed-refresh', 'user':{'id':'owner'}}
    monkeypatch.setattr(auth, 'auth_request', fake)
    cloud_client.cookies.set(auth.ACCESS, 'remembered')
    cloud_client.cookies.set(auth.REFRESH, 'remembered-refresh')
    response = cloud_client.get('/login')
    assert response.status_code == 303 and response.headers['location'] == '/'
    assert response.headers['cache-control'] == 'no-store'
    if expired:
        cookies = response.headers.get_list('set-cookie')
        assert len(cookies) == 2
        assert all('Max-Age=2592000' in cookie and 'Secure' in cookie and 'HttpOnly' in cookie for cookie in cookies)


@pytest.mark.parametrize('user', [None, {'id':'someone-else'}])
def test_invalid_remembered_session_stays_on_login(cloud_client, monkeypatch, user):
    async def fake(*args, **kwargs):
        return user
    monkeypatch.setattr(auth, 'auth_request', fake)
    cloud_client.cookies.set(auth.ACCESS, 'invalid')
    response = cloud_client.get('/login')
    assert response.status_code == 200
    assert any(auth.ACCESS in cookie and 'Max-Age=0' in cookie for cookie in response.headers.get_list('set-cookie'))


def test_navigation_without_cookies_does_not_erase_remembered_session(cloud_client):
    for path in ['/', '/login']:
        response = cloud_client.get(path)
        assert not any(auth.ACCESS in cookie or auth.REFRESH in cookie
                       for cookie in response.headers.get_list('set-cookie'))


def test_return_login_outage_preserves_session_for_retry(cloud_client, monkeypatch):
    async def unavailable(*args, **kwargs):
        raise HTTPException(503, 'Sign-in temporarily unavailable')
    monkeypatch.setattr(auth, 'auth_request', unavailable)
    cloud_client.cookies.set(auth.ACCESS, 'remembered')
    response = cloud_client.get('/login')
    assert response.status_code == 503
    assert 'Sign-in temporarily unavailable' in response.text
    assert not any('Max-Age=0' in cookie for cookie in response.headers.get_list('set-cookie'))


def test_account_can_sign_out_after_browser_session_cookie_is_lost(cloud_client, monkeypatch):
    async def fake(settings, method, path, **kwargs):
        return {'id':'owner','email':'athlete@example.com'} if path == 'user' else {}
    monkeypatch.setattr(auth, 'auth_request', fake)
    cloud_client.cookies.set(auth.ACCESS, 'remembered')
    response = cloud_client.get('/account')
    assert response.status_code == 200
    assert 'athlete@example.com' in response.text
    timing = response.headers['server-timing']
    assert 'auth;dur=' in timing
    assert 'app;dur=' in timing
    assert 'total;dur=' in timing
    csrf = cloud_client.cookies['csrf_token']
    assert csrf in response.text
    response = cloud_client.post('/logout', data={'csrf_token':csrf})
    assert response.status_code == 303 and response.headers['location'] == '/login'


def test_bottom_navigation_has_account_and_omits_video_coach_tabs():
    nav = (main.APP_DIRECTORY / 'templates' / 'shared/nav.html').read_text()
    assert 'href="/account"' in nav
    assert 'href="/videos"' not in nav
    assert 'href="/coaching"' not in nav
