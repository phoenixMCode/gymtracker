"""Saved split library. Day revisions remain available to existing sessions."""
import json



def require_split(db, split_id):
    row = db.execute('SELECT * FROM split_templates WHERE id=?', (split_id,)).fetchone()
    if not row:
        raise ValueError('Split not found')
    return row


def clean_name(value):
    value = value.strip()
    if not value or len(value) > 120:
        raise ValueError('Use a name between 1 and 120 characters')
    return value


def library(db):
    return db.execute(
        'SELECT s.*, (SELECT COUNT(*) FROM split_days d WHERE d.split_id=s.id AND d.day_order>0) AS day_count '
        'FROM split_templates s ORDER BY s.is_active DESC,s.id DESC'
    ).fetchall()


def revision_days(db, split_id):
    require_split(db, split_id)
    days = db.execute(
        'SELECT * FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order', (split_id,)
    ).fetchall()
    result = []
    for day in days:
        items = db.execute(
            'SELECT t.*,e.display_name FROM template_exercises t JOIN exercises e ON e.id=t.exercise_id '
            'WHERE t.split_day_id=? ORDER BY t.exercise_order', (day['id'],)
        ).fetchall()
        result.append({**dict(day), 'items': [dict(item) for item in items]})
    return result


def archive_schedule(db, split_id):
    # Negative positions retain the original dates and day references outside the live queue.
    minimum = db.execute(
        'SELECT MIN(position) AS n FROM training_calendar_entries WHERE split_id=?', (split_id,)
    ).fetchone()['n'] or 0
    rows = db.execute(
        'SELECT position FROM training_calendar_entries WHERE split_id=? AND position>0 ORDER BY position',
        (split_id,)
    ).fetchall()
    for index, row in enumerate(rows, 1):
        db.execute('UPDATE training_calendar_entries SET position=? WHERE split_id=? AND position=?',
                   (min(minimum, 0) - index, split_id, row['position']))
    db.execute('DELETE FROM training_calendar_state WHERE split_id=?', (split_id,))


def activate(db, split_id):
    require_split(db, split_id)
    if not revision_days(db, split_id):
        raise ValueError('Add a workout day before activating this split')
    current = db.execute('SELECT id FROM split_templates WHERE is_active=1').fetchone()
    if current and current['id'] == split_id:
        return
    archive_schedule(db, split_id)
    db.execute('UPDATE split_templates SET is_active=0 WHERE is_active=1')
    db.execute('UPDATE split_templates SET is_active=1,effective_at=? WHERE id=?',
               (utc_timestamp(), split_id))


def utc_timestamp():
    from app.workouts.training import utc_now
    return utc_now()


def create_saved(db, name):
    cursor = db.execute('INSERT INTO split_templates(name,is_active,effective_at) VALUES(?,0,?)',
                        (clean_name(name), utc_timestamp()))
    return cursor.lastrowid


ITEM_FIELDS = ('target_sets', 'target_reps_min', 'target_reps_max', 'tempo', 'rest_seconds',
               'effort_target', 'classification', 'fixed_sets', 'label')


def insert_day(db, split_id, name, order, phase_kind='normal'):
    return db.execute(
        'INSERT INTO split_days(split_id,day_name,day_order,phase_kind) VALUES(?,?,?,?)',
        (split_id, clean_name(name), order, phase_kind)
    ).lastrowid


def insert_item(db, day_id, exercise_id, order, source=None):
    values = [source[field] for field in ITEM_FIELDS] if source else [None, None, None, None, None, None, '', None, '']
    db.execute(
        'INSERT INTO template_exercises(split_day_id,exercise_id,exercise_order,' + ','.join(ITEM_FIELDS) + ') '
        'VALUES(' + ','.join('?' for _ in range(3 + len(values))) + ')',
        (day_id, exercise_id, order, *values)
    )


def duplicate(db, split_id, name):
    days = revision_days(db, split_id)
    new_id = create_saved(db, name)
    mapping = {}
    for day in days:
        new_day = insert_day(db, new_id, day['day_name'], day['day_order'], day['phase_kind'])
        mapping[day['id']] = new_day
        for item in day['items']:
            insert_item(db, new_day, item['exercise_id'], item['exercise_order'], item)
    pattern = db.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)).fetchone()
    if pattern:
        tokens = [mapping[token] if token is not None else None for token in json.loads(pattern['pattern_json'])
                  if token is None or token in mapping]
        db.execute('INSERT INTO training_calendar_patterns(split_id,pattern_json) VALUES(?,?)',
                   (new_id, json.dumps(tokens)))
    return new_id


def save_revision(db, split_id, name, slots):
    split = require_split(db, split_id)
    name = clean_name(name)
    if not isinstance(slots, list) or not 1 <= len(slots) <= 28:
        raise ValueError('Use between 1 and 28 cycle slots')
    old_days = revision_days(db, split_id)
    pattern_row = db.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)).fetchone()
    by_id = {day['id']: day for day in old_days}
    if pattern_row:
        pattern = json.loads(pattern_row['pattern_json'])
    else:
        from app.workouts.calendar import _default_pattern
        pattern = _default_pattern(db, split_id, list(by_id))
    pattern += [day_id for day_id in by_id if day_id not in pattern]
    original_slots = []
    for token in pattern:
        if token is None:
            original_slots.append({'rest': True})
        elif token in by_id:
            day = by_id[token]
            original_slots.append({'day_id': token, 'name': day['day_name'], 'items': [
                {'template_id': item['id'], 'exercise_id': item['exercise_id'],
                 'targets': {key: item[key] for key in ('target_sets','target_reps_min','target_reps_max')},
                 'fixed_sets': item['fixed_sets']} for item in day['items']]})
    if slots == original_slots:
        db.execute('UPDATE split_templates SET name=? WHERE id=?', (name, split_id))
        return False
    old_items = {item['id']: item for day in old_days for item in day['items']}
    old_day_ids = {day['id'] for day in old_days}
    prepared = []
    for slot in slots:
        if not isinstance(slot, dict):
            raise ValueError('Invalid cycle slot')
        if slot.get('rest') is True:
            prepared.append(None)
            continue
        day_name = clean_name(str(slot.get('name', '')))
        items = slot.get('items', [])
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError('Use at most 100 exercises per day')
        selected = []
        seen = set()
        for item in items:
            if not isinstance(item, dict) or type(item.get('exercise_id')) is not int:
                raise ValueError('Invalid exercise')
            eid = item['exercise_id']
            if eid in seen or not db.execute('SELECT id FROM exercises WHERE id=?', (eid,)).fetchone():
                raise ValueError('Exercise is missing or repeated')
            seen.add(eid)
            source = old_items.get(item.get('template_id'))
            if item.get('template_id') is not None and (not source or source['exercise_id'] != eid):
                raise ValueError('Invalid exercise assignment')
            if source:
                source = dict(source)
            targets = item.get('targets')
            if targets is not None:
                if not isinstance(targets, dict):
                    raise ValueError('Invalid targets')
                fields = ('target_sets', 'target_reps_min', 'target_reps_max')
                values = [targets.get(field) for field in fields]
                if any(v is not None and (type(v) is not int or not 1 <= v <= 1000) for v in values):
                    raise ValueError('Targets must be positive whole numbers')
                if (values[1] is None) != (values[2] is None) or (values[1] is not None and values[2] < values[1]):
                    raise ValueError('Enter a valid rep range')
                if source and source['fixed_sets'] is not None and values[0] != source['fixed_sets']:
                    if item.get('approve_fixed_change') is not True or values[0] is None:
                        raise ValueError('Changing fixed sets requires approval')
                    source['fixed_sets'] = values[0]
                if not source:
                    source = dict(zip(ITEM_FIELDS, [None, None, None, None, None, None, '', None, '']))
                source.update(zip(fields, values))
            selected.append((eid, source))
        original = next((day for day in old_days if day['id'] == slot.get('day_id')), None)
        if slot.get('day_id') is not None and slot['day_id'] not in old_day_ids:
            raise ValueError('Invalid workout day')
        prepared.append((day_name, selected, original['phase_kind'] if original else 'normal', json.dumps(slot, sort_keys=True) if original else None))
    if not any(prepared):
        raise ValueError('Add at least one workout day')
    # A revision gets new day IDs so existing sessions keep their original plan.
    archive_schedule(db, split_id)
    for day in old_days:
        db.execute('UPDATE split_days SET day_order=? WHERE id=?', (-day['id'], day['id']))
    tokens = []
    order = 0
    revisions = {}
    for slot in prepared:
        if slot is None:
            tokens.append(None)
            continue
        day_name, items, phase, key = slot
        if key is not None and key in revisions:
            tokens.append(revisions[key])
            continue
        order += 1
        day_id = insert_day(db, split_id, day_name, order, phase)
        tokens.append(day_id)
        if key is not None:
            revisions[key] = day_id
        for index, (eid, source) in enumerate(items, 1):
            insert_item(db, day_id, eid, index, source)
    db.execute(
        'INSERT INTO training_calendar_patterns(split_id,pattern_json) VALUES(?,?) '
        'ON CONFLICT(split_id) DO UPDATE SET pattern_json=excluded.pattern_json', (split_id, json.dumps(tokens))
    )
    db.execute('UPDATE split_templates SET name=? WHERE id=?', (name, split_id))
    if split['is_active']:
        db.execute('UPDATE split_templates SET effective_at=? WHERE id=?', (utc_timestamp(), split_id))
    return True



def cycle_overview(db, split_id):
    from app.workouts.calendar import _default_pattern
    days = revision_days(db, split_id)
    by_id = {day['id']: day for day in days}
    row = db.execute('SELECT pattern_json FROM training_calendar_patterns WHERE split_id=?', (split_id,)).fetchone()
    pattern = json.loads(row['pattern_json']) if row else _default_pattern(db, split_id, list(by_id)) if days else []
    pattern += [day_id for day_id in by_id if day_id not in pattern]
    return [
        {'name': 'Rest day', 'count': None} if token is None
        else {'name': by_id[token]['day_name'], 'count': len(by_id[token]['items']),
              'exercises': [item['label'] or item['display_name'] for item in by_id[token]['items']]}
        for token in pattern if token is None or token in by_id
    ]
