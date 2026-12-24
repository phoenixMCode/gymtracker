from datetime import date

from app.analytics.workouts import muscle_volume


def test_muscle_volume_counts_recent_work_sets_by_primary_targets():
    rows = [
        {'exercise_id': 1, 'set_kind': 'work', 'date': '2026-01-30'},
        {'exercise_id': 1, 'set_kind': 'work', 'date': '2026-01-20'},
        {'exercise_id': 2, 'set_kind': 'work', 'date': '2026-01-25'},
        {'exercise_id': 1, 'set_kind': 'warmup', 'date': '2026-01-30'},
        {'exercise_id': 1, 'set_kind': 'work', 'date': '2025-12-30'},
    ]
    roles = {
        1: {'primary': {'Chest', 'Triceps'}},
        2: {'primary': {'Chest'}},
    }
    volume = muscle_volume(
        None, rows=rows, roles=roles, today=date(2026, 1, 30), days=30,
    )
    assert volume['total'] == 5
    assert [
        (group['name'], group['sets'], group['share'], group['category'], group['shade_index'])
        for group in volume['groups']
    ] == [
        ('Chest', 3, 0.6, 'Chest', 0),
        ('Triceps', 2, 0.4, 'Arms', 3),
    ]
    assert [(category['name'], category['sets']) for category in volume['categories']] == [
        ('Chest', 3), ('Abs', 0), ('Back', 0), ('Arms', 2), ('Shoulders', 0), ('Legs', 0),
    ]


def test_muscle_volume_categories_cover_every_primary_group():
    groups = {
        'Chest', 'Serratus anterior', 'Abdominals', 'Obliques', 'Lats', 'Trapezius',
        'Rhomboids', 'Spinal erectors', 'Biceps', 'Brachialis', 'Forearms', 'Triceps',
        'Front delts', 'Side delts', 'Rear delts', 'Rotator cuff', 'Quadriceps',
        'Hamstrings', 'Glutes', 'Adductors', 'Calves',
    }
    volume = muscle_volume(
        None,
        rows=[{'exercise_id': 1, 'set_kind': 'work', 'date': '2026-01-30'}],
        roles={1: {'primary': groups}},
        today=date(2026, 1, 30),
    )
    categorized = {
        group['name']
        for category in volume['categories']
        for group in category['groups']
    }
    assert categorized == groups
    assert sum(category['sets'] for category in volume['categories']) == volume['total']
