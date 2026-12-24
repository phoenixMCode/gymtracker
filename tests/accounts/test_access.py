from fastapi.testclient import TestClient

from app.main import app


def test_unapproved_host_rejected():
    with TestClient(app, base_url="http://untrusted.invalid") as client:
        assert client.get("/health").status_code == 400


def test_unapproved_source_rejected_even_with_forwarded_header(monkeypatch):
    monkeypatch.setenv("ALLOWED_CLIENT_IPS", "100.74.51.19")
    with TestClient(app) as client:
        assert client.get("/health", headers={"X-Forwarded-For": "100.74.51.19"}).status_code == 403


def test_approved_source_allowed(monkeypatch):
    monkeypatch.setenv("ALLOWED_CLIENT_IPS", "testclient")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
