"""Run with python -m app.integrations.pc_worker on the PC. No inbound port or DB password needed."""
import os
import time
from urllib.parse import urlparse

import httpx

from app.integrations.ollama import chat, propose_json


def run_once(client, cloud_url, ollama_url, model):
    try:
        tags = httpx.get(ollama_url + '/api/tags', timeout=3)
        tags.raise_for_status()
        ready = any(item.get('name') == model for item in tags.json().get('models', []))
    except (httpx.HTTPError, ValueError):
        ready = False
    response = client.post(cloud_url + '/worker/poll', json={'ready': ready})
    response.raise_for_status()
    job = response.json().get('job')
    if not job:
        return
    try:
        result = (chat(ollama_url, model, job['question'], job['context']) if job['kind'] == 'chat'
                  else propose_json(ollama_url, model, job['context']))
        payload = {'lease': job['lease'], 'result': result, 'failed': False}
    except Exception:
        payload = {'lease': job['lease'], 'result': None, 'failed': True}
    # A network retry sends the same result and lease, never repeats inference.
    for attempt in range(3):
        try:
            response = client.post(cloud_url + '/worker/jobs/' + job['id'], json=payload)
            response.raise_for_status()
            return
        except httpx.HTTPError:
            if attempt == 2:
                raise
            time.sleep(2)


def main():
    cloud_url = os.environ.get('CLOUD_APP_URL', '').rstrip('/')
    token = os.environ.get('PC_WORKER_TOKEN', '')
    ollama_url = os.environ.get('OLLAMA_BASE_URL', 'http://127.0.0.1:11434').rstrip('/')
    model = os.environ.get('OLLAMA_MODEL', 'gym-coach:1')
    if urlparse(cloud_url).scheme != 'https' or len(token) < 32:
        raise SystemExit('Set CLOUD_APP_URL (HTTPS) and PC_WORKER_TOKEN (at least 32 random characters).')
    if urlparse(ollama_url).hostname not in {'127.0.0.1', 'localhost', '::1'}:
        raise SystemExit('Ollama must remain loopback-only.')
    with httpx.Client(headers={'Authorization': 'Bearer ' + token}, timeout=75) as client:
        print('PC coach running. Keep this process open; Ctrl+C stops it.')
        while True:
            try:
                run_once(client, cloud_url, ollama_url, model)
            except httpx.HTTPError:
                print('Cloud connection unavailable; retrying. Workout tracking is independent of this worker.')
            time.sleep(15)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
