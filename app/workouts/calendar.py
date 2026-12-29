"""Rolling split recommendations with persistent date shifts."""
import json
from datetime import date, timedelta

from app.programs.phases import local_today

ROTATION = ('low1', 'up1', None, 'sharms', None, 'low2', 'up2', None, 'sharms')
DEFAULT_ROLE_CYCLE = ('low1', 'up1', None, 'sharms', None, 'low2', 'up2', None, 'sharms')
LEGACY_CURSOR = {index: index for index in range(len(ROTATION))}
HORIZON = 5
CALENDAR_DAYS = 7
FIRST_SEQUENCE_INDEX = 3


def _normalized(value):
    return ''.join(character for character in value.casefold() if character.isalnum())


def short_day_name(day_name):
    normalized = _normalized(day_name)
    labels = (
        ('lower1', 'L1'), ('low1', 'L1'),
        ('upper1', 'U1'), ('up1', 'U1'),
        ('lower2', 'L2'), ('low2', 'L2'),
        ('upper2', 'U2'), ('up2', 'U2'),
        ('shouldersarms', 'SA'), ('sharms', 'SA'),
    )
    return next((label for prefix, label in labels if normalized.startswith(prefix)), day_name)


def _split_days(database, split_id):
    rows = database.execute(
        'SELECT id,day_name FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order',
        (split_id,),
    ).fetchall()
    aliases = {
        'low1': ('low1', 'lower1'),
        'up1': ('up1', 'upper1'),
        'low2': ('low2', 'lower2'),
        'up2': ('up2', 'upper2'),
        'sharms': ('sharms', 'shouldersarms', 'shouldersandarms'),
    }
    mapped = {}
    for role, names in aliases.items():
        matches = [
            row for row in rows
            if any(_normalized(row['day_name']).startswith(name) for name in names)
        ]
        if len(matches) != 1:
            raise ValueError(f'Active split must have one matching day for {role}')
        mapped[role] = matches[0]['id']
    return mapped


def _fill_horizon(database, split_id, pattern):
    state = database.execute(
        'SELECT * FROM training_calendar_state WHERE split_id=?',
        (split_id,),
    ).fetchone()
    rows = database.execute(
        'SELECT COUNT(*) AS count FROM training_calendar_entries WHERE split_id=? AND position>0',
        (split_id,),
    ).fetchone()
    count = rows['count']
    position = state['next_position']
    sequence_index = state['next_sequence_index']
    planned_date = date.fromisoformat(state['next_date'])
    while count < HORIZON:
        split_day_id = pattern[sequence_index]
        if split_day_id is None:
            planned_date += timedelta(days=1)
            sequence_index = (sequence_index + 1) % len(pattern)
            continue
        database.execute(
            'INSERT INTO training_calendar_entries(split_id,position,sequence_index,planned_date,split_day_id) VALUES(?,?,?,?,?)',
            (split_id, position, sequence_index, planned_date.isoformat(), split_day_id),
        )
        count += 1
        position += 1
        sequence_index = (sequence_index + 1) % len(pattern)
        planned_date += timedelta(days=1)
    database.execute(
        'UPDATE training_calendar_state SET next_position=?,next_sequence_index=?,next_date=? WHERE split_id=?',
        (position, sequence_index, planned_date.isoformat(), split_id),
    )


def prepare_schedule(database, split_id, today=None):
    today = today or local_today()
    day_ids = [row['id'] for row in database.execute(
        'SELECT id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order', (split_id,)
    ).fetchall()]
    if not day_ids:
        raise ValueError('Add at least one workout day before scheduling workouts')
    pattern = _ensure_pattern(database, split_id, day_ids)
    state = database.execute(
        'SELECT * FROM training_calendar_state WHERE split_id=?',
        (split_id,),
    ).fetchone()
    if not state:
        try:
            shoulder_day = _split_days(database, split_id)['sharms']
            first_index = pattern.index(shoulder_day)
        except (ValueError, KeyError):
            first_index = 0
        database.execute(
            'INSERT INTO training_calendar_state(split_id,next_position,next_sequence_index,next_date) VALUES(?,?,?,?)',
            (split_id, 1, first_index, (today + timedelta(days=1)).isoformat()),
        )

    while True:
        entry = database.execute(
            'SELECT * FROM training_calendar_entries WHERE split_id=? AND position>0 ORDER BY position LIMIT 1',
            (split_id,),
        ).fetchone()
        if not entry or date.fromisoformat(entry['planned_date']) >= today:
            break
        logged = database.execute(
            "SELECT 1 FROM sessions s JOIN performed_sets p ON p.session_id=s.id "
            "WHERE s.split_day_id=? AND s.workout_date=? AND s.status IN ('in_progress','completed') "
            "AND p.deleted_at IS NULL LIMIT 1",
            (entry['split_day_id'], entry['planned_date']),
        ).fetchone()
        if logged:
            database.execute(
                'DELETE FROM training_calendar_entries WHERE split_id=? AND position>0 AND position=?',
                (split_id, entry['position']),
            )
        else:
            later = database.execute(
                'SELECT position,planned_date FROM training_calendar_entries WHERE split_id=? AND position>0 ORDER BY position',
                (split_id,),
            ).fetchall()
            for item in later:
                shifted = date.fromisoformat(item['planned_date']) + timedelta(days=1)
                database.execute(
                    'UPDATE training_calendar_entries SET planned_date=? WHERE split_id=? AND position=?',
                    (shifted.isoformat(), split_id, item['position']),
                )
            state = database.execute(
                'SELECT next_date FROM training_calendar_state WHERE split_id=?',
                (split_id,),
            ).fetchone()
            shifted_next = date.fromisoformat(state['next_date']) + timedelta(days=1)
            database.execute(
                'UPDATE training_calendar_state SET next_date=? WHERE split_id=?',
                (shifted_next.isoformat(), split_id),
            )

    _fill_horizon(database, split_id, pattern)
    return database.execute(
        'SELECT e.position,e.sequence_index,e.planned_date,e.split_day_id,d.day_name '
        'FROM training_calendar_entries e JOIN split_days d ON d.id=e.split_day_id '
        'WHERE e.split_id=? AND e.position>0 ORDER BY e.position',
        (split_id,),
    ).fetchall()


def _default_pattern(database, split_id, day_ids):
    try:
        role_ids = _split_days(database, split_id)
    except ValueError:
        ordered = [row['id'] for row in database.execute(
            'SELECT id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order', (split_id,)
        ).fetchall()]
        pattern = []
        for index, day_id in enumerate(ordered, start=1):
            pattern.append(day_id)
            if index % 2 == 0 and index < len(ordered):
                pattern.append(None)
        return pattern or list(day_ids)
    return [None if role is None else role_ids[role] for role in DEFAULT_ROLE_CYCLE]


def _ensure_pattern(database, split_id, day_ids):
    row = database.execute(
        'SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)
    ).fetchone()
    if row:
        pattern = json.loads(row['pattern_json'])
        updated = [item for item in pattern if item is None or item in day_ids]
        updated.extend(day_id for day_id in day_ids if day_id not in updated)
        if not updated:
            updated = list(day_ids)
        if updated != pattern:
            database.execute(
                'UPDATE training_calendar_patterns SET pattern_json=? WHERE split_id=?',
                (json.dumps(updated), split_id),
            )
            state = database.execute(
                'SELECT next_sequence_index FROM training_calendar_state WHERE split_id=?', (split_id,)
            ).fetchone()
            if state and pattern:
                old_index = state['next_sequence_index'] % len(pattern)
                current = pattern[old_index]
                matches = [index for index, item in enumerate(updated) if item == current]
                occurrence = sum(1 for item in pattern[:old_index + 1] if item == current) - 1
                database.execute(
                    'UPDATE training_calendar_state SET next_sequence_index=? WHERE split_id=?',
                    (matches[min(max(occurrence, 0), len(matches) - 1)] if matches else 0, split_id),
                )
            if pattern:
                for entry in database.execute(
                    'SELECT position,split_day_id,sequence_index FROM training_calendar_entries WHERE split_id=? AND position>0',
                    (split_id,),
                ).fetchall():
                    old_index = entry['sequence_index'] % len(pattern)
                    occurrence = sum(
                        1 for item in pattern[:old_index + 1] if item == entry['split_day_id']
                    ) - 1
                    matches = [index for index, item in enumerate(updated) if item == entry['split_day_id']]
                    if matches:
                        database.execute(
                            'UPDATE training_calendar_entries SET sequence_index=? WHERE split_id=? AND position=?',
                            (matches[min(max(occurrence, 0), len(matches) - 1)], split_id, entry['position']),
                        )
        return updated

    pattern = _default_pattern(database, split_id, day_ids)
    database.execute(
        'INSERT INTO training_calendar_patterns(split_id,pattern_json) VALUES(?,?)',
        (split_id, json.dumps(pattern)),
    )
    state = database.execute(
        'SELECT next_sequence_index FROM training_calendar_state WHERE split_id=?', (split_id,)
    ).fetchone()
    if state:
        mapped = LEGACY_CURSOR.get(state['next_sequence_index'], 0)
        next_index = mapped % len(pattern)
        database.execute(
            'UPDATE training_calendar_state SET next_sequence_index=? WHERE split_id=?',
            (next_index, split_id),
        )
        for entry in database.execute(
            'SELECT position,split_day_id,sequence_index FROM training_calendar_entries WHERE split_id=? AND position>0',
            (split_id,),
        ).fetchall():
            old_index = entry['sequence_index'] % len(ROTATION)
            new_index = LEGACY_CURSOR.get(old_index, 0) % len(pattern)
            if pattern[new_index] != entry['split_day_id']:
                matches = [index for index, value in enumerate(pattern) if value == entry['split_day_id']]
                new_index = matches[0] if matches else 0
            database.execute(
                'UPDATE training_calendar_entries SET sequence_index=? WHERE split_id=? AND position=?',
                (new_index, split_id, entry['position']),
            )
    return pattern


def save_calendar_pattern(database, split_id, values):
    day_ids = [row['id'] for row in database.execute(
        'SELECT id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order', (split_id,)
    ).fetchall()]
    if not day_ids:
        raise ValueError('Add at least one workout day before editing the schedule')
    if not isinstance(values, list) or not values or len(values) > 28:
        raise ValueError('The schedule must contain between 1 and 28 slots')
    if any(value is not None and (isinstance(value, bool) or value not in day_ids) for value in values):
        raise ValueError('The schedule contains a workout day outside the active split')
    if set(value for value in values if value is not None) != set(day_ids):
        raise ValueError('Keep every workout day in the schedule at least once')

    old_pattern = _ensure_pattern(database, split_id, day_ids)
    last = database.execute(
        'SELECT split_day_id,sequence_index FROM training_calendar_entries WHERE split_id=? AND position>0 ORDER BY position DESC LIMIT 1',
        (split_id,),
    ).fetchone()
    next_index = 0
    if last:
        old_index = last['sequence_index'] % len(old_pattern)
        old_day = last['split_day_id']
        old_occurrence = sum(1 for item in old_pattern[:old_index + 1] if item == old_day) - 1
        matches = [index for index, item in enumerate(values) if item == old_day]
        chosen = matches[min(max(old_occurrence, 0), len(matches) - 1)] if matches else 0
        next_index = (chosen + 1) % len(values)

    database.execute(
        'INSERT INTO training_calendar_patterns(split_id,pattern_json) VALUES(?,?) '
        'ON CONFLICT(split_id) DO UPDATE SET pattern_json=excluded.pattern_json',
        (split_id, json.dumps(values)),
    )
    if last:
        # Preserve scheduled dates while translating their sequence positions to the saved cycle.
        for entry in database.execute(
            'SELECT position,split_day_id,sequence_index FROM training_calendar_entries WHERE split_id=? AND position>0',
            (split_id,),
        ).fetchall():
            old_index = entry['sequence_index'] % len(old_pattern)
            old_day = entry['split_day_id']
            occurrence = sum(1 for item in old_pattern[:old_index + 1] if item == old_day) - 1
            matches = [index for index, item in enumerate(values) if item == old_day]
            new_index = matches[min(max(occurrence, 0), len(matches) - 1)] if matches else 0
            database.execute(
                'UPDATE training_calendar_entries SET sequence_index=? WHERE split_id=? AND position=?',
                (new_index, split_id, entry['position']),
            )
    state = database.execute(
        'SELECT next_position FROM training_calendar_state WHERE split_id=?', (split_id,)
    ).fetchone()
    if state:
        database.execute(
            'UPDATE training_calendar_state SET next_sequence_index=? WHERE split_id=?',
            (next_index, split_id),
        )

    from app.workouts.training import reorder_split_days
    ordered_days = list(dict.fromkeys(value for value in values if value is not None))
    reorder_split_days(database, split_id, ordered_days)
    return values


def move_schedule(database, split_id, *, mode, position=None, target_date, today=None):
    today = today or local_today()
    target = date.fromisoformat(target_date)
    if target < today:
        raise ValueError('Choose today or a future date')
    entries = prepare_schedule(database, split_id, today)
    if mode == 'all':
        selected = entries[0]
        start_position = selected['position']
    elif mode in {'one', 'one_skip_prior'}:
        selected = next((entry for entry in entries if entry['position'] == position), None)
        if selected is None:
            raise ValueError('That workout is no longer on the plan')
        start_position = selected['position']
    else:
        raise ValueError('Choose a valid plan move')

    delta = (target - date.fromisoformat(selected['planned_date'])).days
    prior = [entry for entry in entries if entry['position'] < start_position]
    if mode == 'one_skip_prior' and target == today:
        # Only discard pending slots in this split. Keep the rotation cursor intact.
        database.execute(
            'DELETE FROM training_calendar_entries WHERE split_id=? AND position>0 AND position<?',
            (split_id, start_position),
        )
    elif prior and target <= date.fromisoformat(prior[-1]['planned_date']):
        raise ValueError('Keep workouts in their planned order')
    for entry in entries:
        if entry['position'] >= start_position:
            moved = date.fromisoformat(entry['planned_date']) + timedelta(days=delta)
            database.execute(
                'UPDATE training_calendar_entries SET planned_date=? WHERE split_id=? AND position=?',
                (moved.isoformat(), split_id, entry['position']),
            )
    state = database.execute(
        'SELECT next_date FROM training_calendar_state WHERE split_id=?',
        (split_id,),
    ).fetchone()
    moved_next = date.fromisoformat(state['next_date']) + timedelta(days=delta)
    database.execute(
        'UPDATE training_calendar_state SET next_date=? WHERE split_id=?',
        (moved_next.isoformat(), split_id),
    )
    return delta


def calendar_days(entries, today=None):
    today = today or local_today()
    if not entries:
        return []
    by_date = {row['planned_date']: row for row in entries}
    days = []
    for offset in range(CALENDAR_DAYS):
        current = today + timedelta(days=offset)
        key = current.isoformat()
        entry = by_date.get(key)
        if entry:
            entry = dict(entry)
            entry['short_name'] = short_day_name(entry['day_name'])
        days.append({
            'date': key,
            'weekday': current.strftime('%a'),
            'weekday_full': current.strftime('%A'),
            'entry': entry,
            'is_today': current == today,
        })
    return days
