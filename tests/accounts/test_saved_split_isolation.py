from dataclasses import replace

from fastapi.testclient import TestClient

from app import main
from app.accounts import auth, tenancy
from app.database.connection import connect, migrate, transaction
from app.database.schema import MIGRATIONS
from app.programs import saved_splits as saved
from app.workouts.training import create_split


def test_saved_split_routes_use_verified_account_scope(tmp_path, monkeypatch):
    owner = '11111111-1111-4111-8111-111111111111'
    other = '22222222-2222-4222-8222-222222222222'
    settings = replace(main.settings, cloud_mode=True, owner_user_id=owner,
                       additional_user_ids=(other,), app_url='https://testserver')
    monkeypatch.setattr(main, 'settings', settings)
    paths = {tenancy.tenant_for(settings, user).schema: tmp_path / (user + '.sqlite3') for user in (owner, other)}
    for user, label in [(owner, 'Owner private'), (other, 'Other private')]:
        with connect(paths[tenancy.tenant_for(settings, user).schema]) as db:
            migrate(db, MIGRATIONS)
            with transaction(db):
                create_split(db, label, ['Day'])
                if user == owner:
                    saved.create_saved(db, 'Owner extra')

    def scoped_connect(_target):
        tenant = tenancy.current.get()
        assert isinstance(tenant, tenancy.Tenant)
        return connect(paths[tenant.schema])

    async def verified(_settings, request):
        user = request.cookies.get(auth.ACCESS)
        if user not in (owner, other):
            return False, None
        request.state.user_id = user
        return True, None

    monkeypatch.setattr(main, 'connect', scoped_connect)
    monkeypatch.setattr(main.preferences, 'load', lambda _target: {'diagram_model':'male','display_units':'lb'})
    monkeypatch.setattr(auth, 'authenticate', verified)
    clients = []
    for user in (owner, other):
        client = TestClient(main.app, base_url='https://testserver', follow_redirects=False)
        client.cookies.set(auth.ACCESS, user)
        clients.append(client)
    owner_page = clients[0].get('/program/splits')
    other_page = clients[1].get('/program/splits')
    assert 'Owner private' in owner_page.text and 'Other private' not in owner_page.text
    assert 'Other private' in other_page.text and 'Owner private' not in other_page.text
    token = clients[1].cookies['csrf_token']
    assert clients[1].get('/program/splits?edit=2').status_code == 404
    assert clients[1].post('/program/splits/2/activate', data={'csrf_token':token, 'user_id':owner}).status_code == 404
    result = clients[1].post('/program/splits/1/library-rename',
                             data={'csrf_token':token, 'name':'Other renamed', 'user_id':owner})
    assert result.status_code == 303
    assert 'Owner private' in clients[0].get('/program/splits').text
    assert 'Other renamed' in clients[1].get('/program/splits').text
