from datetime import date

from app.analytics import muscle_volume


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
    assert volume['groups'] == [
        {'name': 'Chest', 'sets': 3, 'share': 0.6},
        {'name': 'Triceps', 'sets': 2, 'share': 0.4},
    ]
