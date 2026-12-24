"""User/source supplied muscle tags and transparent substitution rankings."""
import json


def set_muscles(db, exercise_id, groups, focus):
    if not db.execute('SELECT 1 FROM exercises WHERE id=?',(exercise_id,)).fetchone():
        raise ValueError('Exercise not found')
    db.execute('DELETE FROM exercise_muscles WHERE exercise_id=?',(exercise_id,))
    for kind, names in [('group',groups),('focus',focus)]:
        for name in dict.fromkeys(n.strip() for n in names if n.strip()):
            if len(name) > 80:
                raise ValueError('Muscle names must be at most 80 characters')
            db.execute('INSERT OR IGNORE INTO muscle_groups(name,kind) VALUES (?,?)',(name,kind))
            db.execute('INSERT OR IGNORE INTO exercise_muscles VALUES (?,(SELECT id FROM muscle_groups WHERE lower(name)=lower(?) AND kind=?))',
                       (exercise_id,name,kind))


def muscle_map(db):
    result = {}
    for row in db.execute('SELECT em.exercise_id,m.name,m.kind FROM exercise_muscles em JOIN muscle_groups m ON m.id=em.muscle_id ORDER BY m.name'):
        result.setdefault(row['exercise_id'],{'group':[],'focus':[]})[row['kind']].append(row['name'])
    return result


def recommend_substitutions(db, exercise_id, limit=12):
    source = db.execute('SELECT * FROM exercises WHERE id=?',(exercise_id,)).fetchone()
    if not source:
        raise ValueError('Exercise not found')
    tags = muscle_map(db)
    primary = {row['exercise_id']: json.loads(row['primary_muscles']) for row in db.execute('SELECT exercise_id,primary_muscles FROM exercise_details')}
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
