"""User/source supplied muscle tags and transparent substitution rankings."""
import json

from app.programs.anatomy import normalized


def normalize_roles(row):
    primary = normalized(json.loads(row['primary_muscles']))
    secondary = normalized(json.loads(row['secondary_muscles']))
    return primary, [m for m in secondary if m not in primary]


def normalized_tags(group, focus):
    groups = normalized(group)
    return {'group': groups, 'focus': [m for m in normalized(focus) if m not in groups]}


def normalize_stored(db):
    """Run inside each account's startup transaction. Leave old dictionary IDs intact."""
    # NOCASE uniqueness means inserting a different spelling of the same case
    # variant would keep returning the old label on every startup.
    for row in db.execute('SELECT id,name FROM muscle_groups').fetchall():
        labels = normalized([row['name']])
        if labels and labels[0] != row['name'] and labels[0].lower() == row['name'].lower():
            db.execute('UPDATE muscle_groups SET name=? WHERE id=?', (labels[0], row['id']))
    for eid, tags in muscle_map(db, raw=True).items():
        if tags != normalized_tags(**tags):
            set_muscles(db, eid, tags['group'], tags['focus'])
    for row in db.execute('SELECT exercise_id,primary_muscles,secondary_muscles FROM exercise_details').fetchall():
        primary, secondary = normalize_roles(row)
        if primary != json.loads(row['primary_muscles']) or secondary != json.loads(row['secondary_muscles']):
            db.execute('UPDATE exercise_details SET primary_muscles=?,secondary_muscles=? WHERE exercise_id=?',
                       (json.dumps(primary), json.dumps(secondary), row['exercise_id']))


def set_muscles(db, exercise_id, groups, focus):
    if not db.execute('SELECT 1 FROM exercises WHERE id=?',(exercise_id,)).fetchone():
        raise ValueError('Exercise not found')
    db.execute('DELETE FROM exercise_muscles WHERE exercise_id=?',(exercise_id,))
    for kind, names in normalized_tags(groups, focus).items():
        for name in names:
            if len(name) > 80:
                raise ValueError('Muscle names must be at most 80 characters')
            db.execute('INSERT OR IGNORE INTO muscle_groups(name,kind) VALUES (?,?)',(name,kind))
            db.execute('INSERT OR IGNORE INTO exercise_muscles VALUES (?,(SELECT id FROM muscle_groups WHERE lower(name)=lower(?) AND kind=?))',
                       (exercise_id,name,kind))


def muscle_map(db, raw=False):
    result = {}
    for row in db.execute('SELECT em.exercise_id,m.name,m.kind FROM exercise_muscles em JOIN muscle_groups m ON m.id=em.muscle_id ORDER BY m.name'):
        result.setdefault(row['exercise_id'],{'group':[],'focus':[]})[row['kind']].append(row['name'])
    if not raw:
        return {eid: normalized_tags(**tags) for eid, tags in result.items()}
    return result


def recommend_substitutions(db, exercise_id, limit=12):
    source = db.execute('SELECT * FROM exercises WHERE id=?',(exercise_id,)).fetchone()
    if not source:
        raise ValueError('Exercise not found')
    tags = muscle_map(db)
    primary = {row['exercise_id']: normalized(json.loads(row['primary_muscles'])) for row in db.execute('SELECT exercise_id,primary_muscles FROM exercise_details')}
    source_tags = tags.get(exercise_id,{'group':[],'focus':[]})
    source_focus = primary.get(exercise_id, source_tags['focus'])
    candidates = []
    for row in db.execute('SELECT * FROM exercises WHERE id<>? AND archived_at IS NULL ORDER BY display_name,id',(exercise_id,)):
        if row['display_name'].casefold() == source['display_name'].casefold():
            continue
        other = tags.get(row['id'],{'group':[],'focus':[]})
        other_focus = primary.get(row['id'], other['focus'])
        shared_focus = sorted(set(source_focus) & set(other_focus))
        shared_groups = sorted(set(source_tags['group']) & set(other['group']))
        if not shared_groups and not shared_focus:
            continue
        if source_focus and other_focus and not shared_focus:
            continue
        score = len(shared_focus)*4 + len(shared_groups)
        equipment_match = bool(source['equipment']) and source['equipment'] == row['equipment']
        score += 2 if equipment_match else 0
        candidates.append({'id':row['id'],'name':row['display_name'],'source_label':row['source_label'],
                           'score':score,'shared_groups':shared_groups,'shared_focus':shared_focus,
                           'equipment_match':equipment_match,'reason':'Shared: '+', '.join(shared_focus or shared_groups)})
    candidates.sort(key=lambda c:(-c['score'],c['name'].casefold(),c['id']))
    seen, result = set(), []
    for candidate in candidates:
        key = candidate['name'].casefold()
        if key not in seen:
            seen.add(key)
            result.append(candidate)
    return result[:limit]
