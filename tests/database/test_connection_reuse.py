from types import SimpleNamespace

import httpx
import pytest
from psycopg.pq import TransactionStatus

from app.accounts import auth
from app.database import postgres


@pytest.mark.asyncio
async def test_auth_reuses_transport_but_still_validates_each_request(monkeypatch):
    calls = []
    def handle(request):
        calls.append(request)
        return httpx.Response(200, json={'id': 'owner'})
    settings = SimpleNamespace(supabase_url='https://example.test', supabase_key='test', owner_user_id='owner')
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(auth, '_client', client)
        request = SimpleNamespace(cookies={auth.ACCESS: 'token'})
        assert await auth.authenticate(settings, request) == (True, None)
        assert await auth.authenticate(settings, request) == (True, None)
    assert len(calls) == 2
    assert all(r.headers['authorization'] == 'Bearer token' for r in calls)


def test_pool_return_rolls_back_unfinished_transaction(monkeypatch):
    calls = []
    raw = SimpleNamespace(closed=False, info=SimpleNamespace(transaction_status=TransactionStatus.INTRANS),
                          rollback=lambda: calls.append('rollback'))
    pool = SimpleNamespace(getconn=lambda: raw, putconn=lambda conn: calls.append(conn))
    monkeypatch.setattr(postgres, '_pool', pool)
    monkeypatch.setattr(postgres, '_pool_url', 'postgresql://test')
    connection = postgres.PostgresConnection('postgresql://test')
    assert connection.raw is raw
    connection.close()
    assert calls == ['rollback', raw]
