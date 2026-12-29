"""Isolation uses real PostgreSQL, never the user's database."""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from urllib.parse import urlparse

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app.accounts import auth, preferences, tenancy
from app import main
from app.accounts.config import validate_configuration
from app.database.connection import connect
from app.database.postgres import connection_pool, PostgresConnection

OWNER = '11111111-1111-4111-8111-111111111111'
OTHER = '22222222-2222-4222-8222-222222222222'
OUTSIDER = '33333333-3333-4333-8333-333333333333'


def configuration(**kwargs):
    return replace(main.settings, owner_user_id=OWNER, additional_user_ids=(OTHER,), **kwargs)


def test_only_configured_verified_ids_are_allowed():
    settings = configuration()
    assert auth.is_allowed(settings, {'id': OWNER})
    assert auth.is_allowed(settings, {'id': OTHER})
    assert not auth.is_allowed(settings, {'id': OUTSIDER, 'user_metadata': {'owner': True}})
    assert not auth.is_allowed(settings, {})
    with pytest.raises(PermissionError):
        tenancy.tenant_for(settings, OUTSIDER)
    with tenancy.scope(tenancy.DENIED), pytest.raises(PermissionError):
        PostgresConnection('postgresql://never-connect')


@pytest.mark.asyncio
async def test_context_isolated_across_concurrent_requests_and_exceptions():
    async def task(user):
        with tenancy.scope(tenancy.tenant_for(configuration(), user)):
            await asyncio.sleep(0)
            return tenancy.current.get().schema
    assert await asyncio.gather(task(OWNER), task(OTHER)) == ['gymtracker', 'gym_' + OTHER.replace('-', '')]
    assert tenancy.current.get() is None
    with pytest.raises(ValueError):
        with tenancy.scope(tenancy.DENIED):
            raise ValueError()
    assert tenancy.current.get() is None


def test_invalid_allowlist_fails_startup():
    settings = configuration(cloud_mode=True, database_url='postgresql://example/db?sslmode=require',
                             supabase_url='https://example.supabase.co', supabase_key='test', app_url='https://example.com')
    validate_configuration(settings)
    with pytest.raises(ValueError, match='UUID'):
        validate_configuration(replace(settings, additional_user_ids=('not-a-uuid',)))
    with pytest.raises(ValueError, match='five'):
        validate_configuration(replace(settings, additional_user_ids=tuple(str(i) for i in range(5))))


@pytest.fixture
def private_database(monkeypatch):
    url = os.getenv('TEST_POSTGRES_URL')
    if not url:
        pytest.skip('Requires disposable local TEST_POSTGRES_URL')
    assert urlparse(url).hostname in {'127.0.0.1', 'localhost'}, 'Never reset a remote database'
    settings = configuration(database_url=url, cloud_mode=True, app_url='https://testserver')
    schemas = [tenancy.tenant_for(settings, user).schema for user in (OWNER, OTHER)]
    def clean():
        with psycopg.connect(url, autocommit=True) as db:
            for schema in schemas:
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
                db.execute(sql.SQL('DROP ROLE IF EXISTS {}').format(sql.Identifier(schema + '_app')))
    clean()
    monkeypatch.setattr(main, 'settings', settings)
    try:
        with connection_pool(url):
            tenancy.initialize(settings)
            yield settings
    finally:
        clean()


def test_private_data_permissions_pool_reuse_and_owner_binding(private_database):
    settings = private_database
    for user, label in [(OWNER, 'Owner only'), (OTHER, 'Other only')]:
        with tenancy.scope(tenancy.tenant_for(settings, user)), connect(settings.database_target) as db:
            assert db.execute('SELECT count(*) FROM split_templates').fetchone()[0] > 0
            assert db.execute('SELECT count(*) FROM sessions').fetchone()[0] == 0
            db.execute('INSERT INTO exercises(stable_id,display_name) VALUES(?,?)', ('private', label))
    # Each borrow resets role/search_path, including after a permission error.
    for user, label, foreign in [(OTHER, 'Other only', 'gymtracker'), (OWNER, 'Owner only', schemas_other())] * 2:
        with tenancy.scope(tenancy.tenant_for(settings, user)), connect(settings.database_target) as db:
            assert db.execute("SELECT display_name FROM exercises WHERE stable_id='private'").fetchone()[0] == label
            for statement in [f'SELECT * FROM {foreign}.exercises', f"UPDATE {foreign}.exercises SET display_name='leaked'", 'DELETE FROM account_owner', 'CREATE TABLE unauthorized (id INTEGER)']:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    db.execute(statement)
    tenancy.initialize(settings)  # Idempotent restart preserves both histories.
    with pytest.raises(ValueError, match='owner mismatch'):
        tenancy.initialize(replace(settings, owner_user_id=OUTSIDER))


def schemas_other():
    return 'gym_' + OTHER.replace('-', '')


def test_concurrent_http_accounts_and_owner_worker(private_database, monkeypatch):
    settings = private_database
    for user in (OWNER, OTHER):
        with tenancy.scope(tenancy.tenant_for(settings, user)):
            preferences.save(settings.database_target, 'male', 'lb')
    with tenancy.scope(tenancy.tenant_for(settings, OWNER)), connect(settings.database_target) as db:
        db.execute("INSERT INTO sessions(id,stable_id,name,status,planned_at,started_at) VALUES(10001,'private-workout','Owner secret workout','completed','2026-12-22T12:00:00Z','2026-12-22T12:00:00Z')")
    async def verified(settings, method, path, **kwargs):
        return {'id': kwargs.get('token'), 'email': kwargs.get('token') + '@example.test'}
    monkeypatch.setattr(auth, 'auth_request', verified)
    # Do not run lifespan: this fixture has already provisioned the disposable DB.
    def check(user):
        client = TestClient(main.app, base_url='https://testserver', follow_redirects=False)
        client.cookies.set(auth.ACCESS, user)
        response = client.get('/account')
        assert response.status_code == 200
        assert response.headers['X-Account-ID'] == user
        assert user + '@example.test' in response.text
        assert (OTHER if user == OWNER else OWNER) + '@example.test' not in response.text
        return client
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(check, [OWNER, OTHER] * 4))
    client = check(OTHER)
    assert 'Owner secret workout' not in client.get('/history').text
    assert 'Owner secret workout' not in client.get('/export/workout-history').text
    csrf = client.cookies['csrf_token']
    assert client.post('/sessions/10001/reopen', data={'csrf_token': csrf}).status_code == 404
    assert client.post('/body-weight', data={'csrf_token': csrf, 'weight': 77, 'units': 'kg', 'measured_at': '2026-12-23', 'user_id': OWNER}).status_code == 303
    with tenancy.scope(tenancy.tenant_for(settings, OWNER)), connect(settings.database_target) as db:
        assert db.execute('SELECT count(*) FROM body_weight_entries').fetchone()[0] == 0
        assert db.execute('SELECT status FROM sessions WHERE id=10001').fetchone()[0] == 'completed'
    with tenancy.scope(tenancy.tenant_for(settings, OTHER)), connect(settings.database_target) as db:
        assert db.execute('SELECT weight FROM body_weight_entries').fetchone()[0] == 77
    for path in ['/videos', '/coaching', '/coaching/chat']:
        assert client.get(path).status_code == 403
    assert client.post('/worker/poll', json={'ready': True}).status_code == 401
    client.cookies.set(auth.ACCESS, OUTSIDER)
    assert client.get('/history').status_code == 303


def test_preferences_are_private_and_new_users_onboard_independently(private_database, monkeypatch):
    settings = private_database
    async def verified(settings, method, path, **kwargs):
        return {'id': kwargs['token']}
    monkeypatch.setattr(auth, 'auth_request', verified)
    for user, model, units in [(OWNER, 'male', 'lb'), (OTHER, 'female', 'kg')]:
        client = TestClient(main.app, base_url='https://testserver', follow_redirects=False)
        client.cookies.set(auth.ACCESS, user)
        assert client.get('/overview').headers['location'] == '/onboarding'
        client.get('/onboarding')
        result = client.post('/account/preferences', data={'csrf_token': client.cookies['csrf_token'],
                             'diagram_model':model, 'display_units':units, 'onboarding':'true', 'user_id':OTHER})
        assert result.headers['location'] == '/overview'
        assert client.get('/overview').status_code == 200
    for user, model, units in [(OWNER, 'male', 'lb'), (OTHER, 'female', 'kg')]:
        with tenancy.scope(tenancy.tenant_for(settings, user)):
            assert preferences.load(settings.database_target) == {'diagram_model':model, 'display_units':units}


@pytest.mark.asyncio
async def test_allowed_account_refresh_and_revocation(monkeypatch):
    from types import SimpleNamespace
    settings = configuration()
    async def refresh(*args, **kwargs):
        return {'access_token': 'new', 'refresh_token': 'next', 'user': {'id': OTHER}}
    monkeypatch.setattr(auth, 'auth_request', refresh)
    request = SimpleNamespace(cookies={auth.REFRESH: 'old'}, state=SimpleNamespace())
    allowed, session = await auth.authenticate(settings, request)
    assert allowed and session and request.state.user_id == OTHER
    assert await auth.authenticate(replace(settings, additional_user_ids=()), request) == (False, None)


def test_saved_split_edits_stay_in_private_postgres_schema(private_database):
    from datetime import date
    from app.programs import saved_splits as saved
    from app.database.connection import transaction
    from app.workouts.calendar import prepare_schedule

    settings = private_database
    with tenancy.scope(tenancy.tenant_for(settings, OWNER)), connect(settings.database_target) as db, transaction(db):
        original = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()['id']
        copied = saved.duplicate(db, original, 'Owner copy')
        days = saved.revision_days(db, copied)
        saved.save_revision(db, copied, 'Owner edited', [
            {'day_id':days[0]['id'], 'name':'Empty day', 'items':[]}, {'rest':True},
        ])
        saved.activate(db, copied)
        assert prepare_schedule(db, copied, date(2026, 12, 28))[0]['planned_date'] == '2026-12-29'
    with tenancy.scope(tenancy.tenant_for(settings, OTHER)), connect(settings.database_target) as db:
        assert not db.execute("SELECT 1 FROM split_templates WHERE name='Owner edited'").fetchone()
        assert db.execute('SELECT name FROM split_templates WHERE is_active=1').fetchone()['name'] != 'Owner edited'
