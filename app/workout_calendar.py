"""Rolling split recommendations with persistent date shifts."""
from datetime import date, timedelta

from app.phases import local_today

ROTATION = ('low1', 'up1', None, 'sharms', None, 'low2', 'up2', None, 'sharms')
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
        'SELECT id,day_name FROM split_days WHERE split_id=? ORDER BY day_order',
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


def _fill_horizon(database, split_id, day_ids):
    state = database.execute(
        'SELECT * FROM training_calendar_state WHERE split_id=?',
        (split_id,),
    ).fetchone()
    rows = database.execute(
        'SELECT COUNT(*) AS count FROM training_calendar_entries WHERE split_id=?',
        (split_id,),
    ).fetchone()
    count = rows['count']
    position = state['next_position']
    sequence_index = state['next_sequence_index']
    planned_date = date.fromisoformat(state['next_date'])
    while count < HORIZON:
        role = ROTATION[sequence_index]
        if role is None:
            # Keep the legacy cursor slot at index 4 for stored schedules, but
            # don't consume a calendar day for the rest that used to follow SA.
            if sequence_index != 4:
                planned_date += timedelta(days=1)
            sequence_index = (sequence_index + 1) % len(ROTATION)
            continue
        database.execute(
            'INSERT INTO training_calendar_entries(split_id,position,sequence_index,planned_date,split_day_id) VALUES(?,?,?,?,?)',
            (split_id, position, sequence_index, planned_date.isoformat(), day_ids[role]),
        )
        count += 1
        position += 1
        sequence_index = (sequence_index + 1) % len(ROTATION)
        planned_date += timedelta(days=1)
    database.execute(
        'UPDATE training_calendar_state SET next_position=?,next_sequence_index=?,next_date=? WHERE split_id=?',
        (position, sequence_index, planned_date.isoformat(), split_id),
    )


def prepare_schedule(database, split_id, today=None):
    today = today or local_today()
    day_ids = _split_days(database, split_id)
    state = database.execute(
        'SELECT * FROM training_calendar_state WHERE split_id=?',
        (split_id,),
    ).fetchone()
    if not state:
        database.execute(
            'INSERT INTO training_calendar_state(split_id,next_position,next_sequence_index,next_date) VALUES(?,?,?,?)',
            (split_id, 1, FIRST_SEQUENCE_INDEX, (today + timedelta(days=1)).isoformat()),
        )

    while True:
        entry = database.execute(
            'SELECT * FROM training_calendar_entries WHERE split_id=? ORDER BY position LIMIT 1',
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
                'DELETE FROM training_calendar_entries WHERE split_id=? AND position=?',
                (split_id, entry['position']),
            )
        else:
            later = database.execute(
                'SELECT position,planned_date FROM training_calendar_entries WHERE split_id=? ORDER BY position',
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

    _fill_horizon(database, split_id, day_ids)
    return database.execute(
        'SELECT e.position,e.sequence_index,e.planned_date,e.split_day_id,d.day_name '
        'FROM training_calendar_entries e JOIN split_days d ON d.id=e.split_day_id '
        'WHERE e.split_id=? ORDER BY e.position',
        (split_id,),
    ).fetchall()


def move_schedule(database, split_id, *, mode, position=None, target_date, today=None):
    today = today or local_today()
    target = date.fromisoformat(target_date)
    if target < today:
        raise ValueError('Choose today or a future date')
    entries = prepare_schedule(database, split_id, today)
    if mode == 'all':
        selected = entries[0]
        start_position = selected['position']
    elif mode == 'one':
        selected = next((entry for entry in entries if entry['position'] == position), None)
        if selected is None:
            raise ValueError('That workout is no longer on the plan')
        start_position = selected['position']
    else:
        raise ValueError('Choose a valid plan move')

    delta = (target - date.fromisoformat(selected['planned_date'])).days
    prior = [entry for entry in entries if entry['position'] < start_position]
    if prior and target <= date.fromisoformat(prior[-1]['planned_date']):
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
            'entry': entry,
            'is_today': current == today,
        })
    return days
