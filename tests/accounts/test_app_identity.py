import struct

from fastapi.testclient import TestClient
import app.main as main


def test_install_assets_are_served_and_icons_have_declared_sizes():
    with TestClient(main.app) as client:
        manifest = client.get('/static/manifest.webmanifest')
        assert manifest.status_code == 200
        assert manifest.json()['start_url'] == '/overview'
        for size in (32, 180, 192, 512):
            icon = client.get(f'/static/icon-{size}.png')
            assert icon.status_code == 200
            assert icon.content[:8] == b'\x89PNG\r\n\x1a\n'
            assert struct.unpack('!II', icon.content[16:24]) == (size, size)
        worker = client.get('/static/workout-worker.js')
        assert worker.status_code == 200
        assert 'javascript' in worker.headers['content-type']
        assert 'immutable' not in worker.headers['cache-control']
        for path in (
            '/static/anatomy/male/front.webp',
            '/static/anatomy/male/back.webp',
            '/static/anatomy/female/front.webp',
            '/static/anatomy/female/back.webp',
            '/static/muscles-front.webp',
            '/static/muscles-female-front.webp',
        ):
            assert client.get(path).status_code == 200
