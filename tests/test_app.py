from fastapi.testclient import TestClient

from pathlib import Path
from app.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_today_page() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Today" in response.text


def test_tab_navigation_prefs_and_private_html_cache_are_in_the_browser():
    js = (Path(__file__).resolve().parent.parent / "app" / "static" / "charts.js").read_text()
    assert "app:navigated" in js
    assert "shellCache" in js
    assert "pointerdown" in js
    assert "history.pushState" in js
