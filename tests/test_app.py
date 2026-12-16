from fastapi.testclient import TestClient

from pathlib import Path
from app.main import ASSET_VERSION, app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_today_page() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Today" in response.text


def test_primary_navigation_replaces_video_and_coach_tabs_with_account():
    template = (Path(__file__).resolve().parent.parent / 'app' / 'templates' / 'nav.html').read_text()
    assert 'href="/account"' in template
    assert 'href="/videos"' not in template
    assert 'href="/coaching"' not in template


def test_tab_navigation_prefs_and_private_html_cache_are_in_the_browser():
    js = (Path(__file__).resolve().parent.parent / "app" / "static" / "charts.js").read_text()
    assert "app:navigated" in js
    assert "shellCache" in js
    assert "pointerdown" in js
    assert "history.pushState" in js


def test_static_asset_urls_are_content_versioned():
    response = client.get("/progress")
    assert response.status_code == 200
    assert f"/static/app.css?v={ASSET_VERSION}" in response.text
    assert f"/static/charts.js?v={ASSET_VERSION}" in response.text
    assert f"/static/calendar.js?v={ASSET_VERSION}" in response.text


def test_every_template_versions_static_assets():
    templates = Path(__file__).resolve().parent.parent / "app" / "templates"
    for template in templates.glob("*.html"):
        for line in template.read_text(encoding="utf-8").splitlines():
            if "/static/" in line:
                assert "?v={{ asset_version }}" in line, template.name
