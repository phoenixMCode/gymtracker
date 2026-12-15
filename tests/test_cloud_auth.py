from dataclasses import replace
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app import auth
from app.config import validate_configuration, get_settings
import app.main as main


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


def test_render_configuration_requires_tls_and_uses_service_origin(monkeypatch):
    monkeypatch.setenv('RENDER', 'true')
    with pytest.raises(ValueError, match='APP_MODE'):
        validate_configuration(main.settings)
    monkeypatch.setenv('RENDER_EXTERNAL_URL', 'https://gymtracker.onrender.com')
    monkeypatch.delenv('APP_URL', raising=False)
    assert get_settings().app_url == 'https://gymtracker.onrender.com'
    configured = replace(main.settings, cloud_mode=True, database_url='postgresql://example/db?sslmode=require',
        supabase_url='https://example.supabase.co', supabase_key='publishable', owner_user_id='owner',
        app_url='https://gymtracker.onrender.com')
    validate_configuration(configured)
    with pytest.raises(ValueError, match='sslmode'):
        validate_configuration(replace(configured, database_url='postgresql://example/db'))
    with pytest.raises(ValueError, match='OWNER_USER_ID'):
        validate_configuration(replace(configured, owner_user_id=''))


def test_all_private_routes_require_login(cloud_client):
    for path in ['/', '/history', '/export/workout-history', '/videos/1/file', '/coaching/chat']:
        result = cloud_client.get(path)
        assert result.status_code == 303 and result.headers['location'] == '/login'
        assert result.headers['cache-control'] == 'no-store'
    assert cloud_client.get('/health').status_code == 200
    assert cloud_client.post('/body-weight', data={'weight': 80}).status_code == 303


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
