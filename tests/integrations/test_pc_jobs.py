import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.accounts import auth
from app.integrations import pc_jobs
from app import main
from app.database.connection import connect


def test_offline_jobs_fail_without_changing_history():
    with connect(main.settings.database_target) as db:
        with pytest.raises(ValueError, match='offline'):
            pc_jobs.enqueue(db, 'chat', {}, 'Question')
        assert db.execute('SELECT COUNT(*) FROM coaching_chat_messages').fetchone()[0] == 0


def test_job_lifecycle_duplicate_result_and_expiration():
    with connect(main.settings.database_target) as db:
        assert pc_jobs.poll(db, True) is None
        job_id = pc_jobs.enqueue(db, 'chat', {}, 'What next?')
        with pytest.raises(ValueError, match='wait'):
            pc_jobs.enqueue(db, 'chat', {}, 'Another?')
        job = pc_jobs.poll(db, True)
        assert job['id'] == job_id
        with pytest.raises(ValueError, match='lease'):
            pc_jobs.finish(db, job_id, 'wrong', 'Keep a steady pace.')
        pc_jobs.finish(db, job_id, job['lease'], 'Keep a steady pace.')
        pc_jobs.finish(db, job_id, job['lease'], 'Keep a steady pace.')
        assert db.execute('SELECT COUNT(*) FROM coaching_chat_messages').fetchone()[0] == 2
        second = pc_jobs.enqueue(db, 'chat', {}, 'What next?')
        db.execute('UPDATE coaching_jobs SET deadline=? WHERE id=?', (time.time()-1, second))
        assert not pc_jobs.status(db)['pending']
        assert pc_jobs.status(db)['error']
        db.execute('UPDATE pc_worker SET last_seen=?', (time.time()-100,))
        assert not pc_jobs.online(db)


def test_invalid_proposal_result_cannot_write():
    with connect(main.settings.database_target) as db:
        pc_jobs.poll(db, True)
        job_id = pc_jobs.enqueue(db, 'proposal', {'load_increment': 2.5})
        job = pc_jobs.poll(db, True)
        with pytest.raises(ValueError):
            pc_jobs.finish(db, job_id, job['lease'], {'weight_delta': 500})
        assert db.execute('SELECT COUNT(*) FROM coaching_proposals').fetchone()[0] == 0
        pc_jobs.finish(db, job_id, job['lease'], None, True)
        assert pc_jobs.status(db)['error']


def test_worker_auth_and_cloud_video_restrictions(monkeypatch):
    monkeypatch.setattr(main, 'settings', replace(main.settings, cloud_mode=True,
        worker_token='x'*40, app_url='https://testserver', owner_user_id='owner'))
    async def owner(settings, request):
        request.state.user_id = settings.owner_user_id
        return True, None
    monkeypatch.setattr(auth, 'authenticate', owner)
    client = TestClient(main.app, base_url='https://testserver')
    assert client.post('/worker/poll', json={'ready': True}).status_code == 401
    assert client.post('/worker/poll', json={'ready': True}, headers={'Authorization':'Bearer ' + 'x'*40}).status_code == 200
    assert 'Videos on your PC' in client.get('/videos').text
    assert client.get('/videos/1/file').status_code == 403
    assert client.post('/videos', files={'file': ('clip.mp4', b'video', 'video/mp4')}).status_code == 403
    assert not list(main.settings.media_path.iterdir())
    assert client.get('/history').status_code == 200


def test_cloud_chat_never_calls_local_ollama(monkeypatch):
    monkeypatch.setattr(main, 'settings', replace(main.settings, cloud_mode=True, app_url='https://testserver', owner_user_id='owner'))
    async def owner(settings, request):
        request.state.user_id = settings.owner_user_id
        return True, None
    monkeypatch.setattr(auth, 'authenticate', owner)
    def forbidden(*args):
        raise AssertionError('Cloud must not invoke Ollama')
    monkeypatch.setattr(main, 'chat', forbidden)
    client = TestClient(main.app, base_url='https://testserver', follow_redirects=False)
    client.cookies.set('csrf_token', 'test-csrf')
    payload = {'message':'How should I train?', 'csrf_token':'test-csrf'}
    assert client.post('/coaching/chat', data=payload).status_code == 503
    with connect(main.settings.database_target) as db:
        pc_jobs.poll(db, True)
    assert client.post('/coaching/chat', data=payload).status_code == 303
    assert 'PC is working' in client.get('/coaching/chat').text


def test_pc_worker_only_sends_inference_result(monkeypatch):
    import httpx

    from app.integrations import pc_worker
    def local_tags(url, **kwargs):
        assert url == 'http://127.0.0.1:11434/api/tags'
        return httpx.Response(200, json={'models':[{'name':'gym-coach:1'}]}, request=httpx.Request('GET', url))
    monkeypatch.setattr(pc_worker.httpx, 'get', local_tags)
    monkeypatch.setattr(pc_worker, 'chat', lambda *args: 'Keep your effort steady.')
    calls = []
    def handler(request):
        import json
        calls.append((request.url.path, json.loads(request.content)))
        if request.url.path.endswith('poll'):
            return httpx.Response(200, json={'job': {'id':'job1','lease':'lease','kind':'chat','question':'Next?', 'context':{}}})
        return httpx.Response(200, json={'ok':True})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        pc_worker.run_once(client, 'https://gym.example', 'http://127.0.0.1:11434', 'gym-coach:1')
    assert calls[0] == ('/worker/poll', {'ready':True})
    assert calls[1][1]['result'] == 'Keep your effort steady.'
