from pathlib import Path

from fastapi.testclient import TestClient

from app.main import ASSET_VERSION, app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_overview_is_the_initial_page_and_workout_picker_remains_available() -> None:
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/overview"
    overview = client.get("/overview")
    assert overview.status_code == 200
    assert "Overview" in overview.text
    workout = client.get("/workout")
    assert workout.status_code == 200
    assert "Today's plan" in workout.text


def test_primary_navigation_replaces_video_and_coach_tabs_with_account():
    template = (Path(__file__).resolve().parent.parent.parent / 'app' / 'templates' / 'shared/nav.html').read_text()
    assert 'href="/account"' in template
    assert 'href="/videos"' not in template
    assert 'href="/coaching"' not in template


def test_tab_navigation_prefs_and_private_html_cache_are_in_the_browser():
    js = (Path(__file__).resolve().parent.parent.parent / "app" / "static" / "charts.js").read_text()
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


def test_calendar_tiles_are_square_and_touch_drag_waits_for_hold():
    css = (Path(__file__).resolve().parent.parent.parent / 'app' / 'static' / 'app.css').read_text()
    js = (Path(__file__).resolve().parent.parent.parent / 'app' / 'static' / 'pointer-drag.js').read_text()
    assert '.calendar-grid#calendar-week > .calendar-day { flex:0 0 60vw; width:60vw; aspect-ratio:1' in css
    assert 'window.setTimeout(() => { if (active === state && !state.blockDrag) begin(state); }, 220)' in js
    assert "documentNode.addEventListener('calendar:pinchstart', state.pinch)" in js
    assert 'config.autoScroll?.(active.point, active)' in js


def test_progress_and_workout_mobile_layout_rules_are_page_scoped():
    root = Path(__file__).resolve().parent.parent.parent / 'app'
    css = (root / 'static' / 'app.css').read_text()
    progress = (root / 'templates' / 'analytics/progress.html').read_text()
    workout = (root / 'templates' / 'workouts/workout_picker.html').read_text()
    assert '.progress-page .progress-link { display:grid; grid-template-columns:minmax(0,1fr);' in css
    assert '.progress-page .progress-link small { display:flex; flex-wrap:wrap;' in css
    assert 'class="progress-exercise-name"' in progress
    assert 'class="progress-chart-action"' in progress
    assert '.workout-landing-page .workout-plan-hero,' in css
    assert 'class="workout-header-chip" data-elapsed-timer' in workout
    assert '.workout-landing-page .resume-workout-timer { display:none; }' in css


def test_strict_script_policy_and_external_coach_chat_asset():
    response = client.get('/coaching/chat')
    assert response.status_code == 200
    assert "script-src 'self'" in response.headers['content-security-policy']
    assert "object-src 'none'" in response.headers['content-security-policy']
    assert "frame-ancestors 'none'" in response.headers['content-security-policy']
    assert f'/static/coaching-chat.js?v={ASSET_VERSION}' in response.text
    assert '<script>' not in response.text
    program = client.get('/program')
    assert program.status_code == 200
    assert f'/static/program.js?v={ASSET_VERSION}' in program.text
    assert '<script>' not in program.text
    assert 'oninput=' not in program.text


def test_every_template_versions_static_assets():
    templates = Path(__file__).resolve().parent.parent.parent / "app" / "templates"
    for template in templates.rglob("*.html"):
        for line in template.read_text(encoding="utf-8").splitlines():
            if "/static/" in line:
                assert "?v={{ asset_version }}" in line, template.name
