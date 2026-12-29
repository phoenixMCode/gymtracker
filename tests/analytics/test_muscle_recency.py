import json
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.analytics.workouts import exercise_group_roles, muscle_recency, recency_color
from app.database.connection import connect, migrate
from app.programs.muscles import set_muscles
from app.database.schema import MIGRATIONS
from app.workouts.training import add_exercise


def _row(set_id, exercise_id, trained_on, exercise, *, status='completed', kind='work', deleted_at=None):
    return {
        'id': set_id,
        'exercise_id': exercise_id,
        'date': trained_on.isoformat(),
        'completed_at': f'{trained_on.isoformat()}T12:00:00Z',
        'display_name': exercise,
        'status': status,
        'set_kind': kind,
        'deleted_at': deleted_at,
    }


def test_recency_colors_hit_day_three_and_seven_endpoints():
    assert recency_color(0) == '#2eae68'
    assert recency_color(3) == '#f2c94c'
    assert recency_color(7) == '#d94848'
    assert recency_color(12) == '#d94848'
    assert recency_color(None) == '#7b8088'


def test_recency_uses_completed_primary_work_sets_and_custom_tags():
    today = date(2026, 12, 16)
    with connect(':memory:') as db:
        migrate(db, MIGRATIONS)
        custom = add_exercise(db, 'Custom lateral raise')
        set_muscles(db, custom['id'], ['Side delts'], ['Lateral deltoid'])
        roles = exercise_group_roles(db)

    rows = [
        _row(1, custom['id'], today - timedelta(days=3), 'Custom lateral raise'),
        _row(2, 2, today - timedelta(days=7), 'Triceps extension'),
        _row(3, 3, today, 'In progress squat', status='in_progress'),
        _row(4, 3, today, 'Warm-up squat', kind='warmup'),
        _row(5, 3, today, 'Cancelled squat', status='cancelled'),
        _row(6, 3, today, 'Deleted squat', deleted_at='2026-12-16T12:00:00Z'),
        _row(7, 4, today - timedelta(days=7), 'Older quad exercise'),
        _row(8, 4, today - timedelta(days=3), 'Recent quad exercise'),
        _row(9, 5, today, 'Glute bridge'),
        _row(10, 6, today, 'Bench press'),
    ]
    roles.update({
        2: {'primary': {'Triceps'}},
        3: {'primary': {'Quadriceps'}},
        4: {'primary': {'Quadriceps'}},
        5: {'primary': {'Glutes'}},
        6: {'primary': {'Chest'}, 'supporting': {'Hamstrings'}},
    })

    coverage = muscle_recency(rows, roles, today=today)

    assert coverage['Side delts']['days_ago'] == 3
    assert coverage['Side delts']['color'] == '#f2c94c'
    assert coverage['Triceps']['days_ago'] == 7
    assert coverage['Triceps']['color'] == '#d94848'
    assert coverage['Quadriceps']['days_ago'] == 3
    assert coverage['Quadriceps']['exercise'] == 'Recent quad exercise'
    assert coverage['Glutes']['days_ago'] == 0
    assert coverage['Glutes']['color'] == '#2eae68'
    assert coverage['Chest']['days_ago'] == 0
    assert coverage['Hamstrings']['last_trained'] is None
    assert coverage['Hamstrings']['color'] == '#7b8088'
    assert coverage['Serratus anterior']['last_trained'] is None


def test_overview_places_inline_muscle_views_before_stats_and_keeps_mobile_controls():
    with TestClient(main.app) as client:
        response = client.get('/overview')
        heavy = client.get('/overview/heavy')

    assert response.status_code == 200
    assert 'class="screen-options overview-options"' in response.text
    assert response.text.index('class="screen-options overview-options"') < response.text.index('overview-heavy-content')
    assert 'data-muscle-figure="front"' in response.text
    assert 'data-muscle-figure="back"' in response.text
    assert 'data-muscle-view=' not in response.text
    assert 'data-muscle-view-toggle' not in response.text
    assert 'data-muscle="chest"' in response.text
    assert 'class="muscle-base-art"' in response.text
    assert 'viewBox="0 0 360 480"' in response.text
    assert 'viewBox="360 0 360 480"' in response.text
    assert 'data-region-axes=' in response.text
    assert 'data-overview-deck' not in response.text
    assert 'aria-label="Last 14 days summary"' in heavy.text


def test_base_art_grayscale_filter_supports_webkit():
    css = (main.STATIC_DIRECTORY / 'muscle-monochrome.css').read_text(encoding='utf-8')

    assert '-webkit-filter: grayscale(100%)' in css
    assert 'filter: grayscale(100%)' in css


def test_front_trap_overlay_is_lowered_without_changing_base_art():
    root = Path(__file__).resolve().parents[2] / 'app' / 'static' / 'anatomy' / 'male'
    overlay = (root.parents[2] / 'templates' / 'anatomy' / 'male' / 'front-overlay.html').read_text(encoding='utf-8')
    regions = json.loads((root / 'regions.json').read_text(encoding='utf-8'))
    lowered = 'M177 75 Q170 79 158 85 Q174 85 190 89 Q188 85 186 80 Q182 79 177 75Z'

    assert overlay.count(f'd="{lowered}"') == 2
    assert regions['front']['paths']['traps'] == lowered
    assert [region['d'] for region in regions['front']['regions']['traps']] == [lowered, lowered]
    assert regions['back']['paths']['traps'] == 'M511 61 L515 78 Q513 87 514 99 L513 136 Q512 147 513 155 Q507 152 499 138 Q490 125 485 103 Q482 90 469 87 L474 84 Q489 78 500 71 Q505 67 506 62Z'
