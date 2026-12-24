"""Combine confirmed equivalent library entries without removing workout records."""
import json
import re
from collections import defaultdict

from app.database.connection import transaction

ALIASES = {'bb squat':'barbell squat','barbell flat bench':'bench press'}


def name_key(name):
    key = re.sub(r'\s+',' ',name.strip()).casefold()
    return ALIASES.get(key,key)


def merge_duplicates(db):
    groups = defaultdict(list)
    for row in db.execute('SELECT * FROM exercises ORDER BY id'):
        # Unnamed placeholders do not establish that two exercises are equivalent.
        if 'enter exercise name' in row['display_name'].casefold():
            continue
        groups[name_key(row['display_name'])].append(dict(row))
    result = []
    with transaction(db):
        for key, rows in groups.items():
            if len(rows)<2:
                continue
            equipment = {r['equipment'].strip().casefold() for r in rows if r['equipment']}
            modes = {r['tracking_mode'] for r in rows if r['tracking_mode']!='unknown'}
            if len(equipment)>1 or len(modes)>1:
                continue
            primary = next((r for r in rows if r['display_name'].strip().casefold()==key),rows[0])
            target = primary['id']
            for old in rows:
                source = old['id']
                if source==target:
                    continue
                db.execute('INSERT INTO exercise_merge_archive(old_id,canonical_id,original_json) VALUES (?,?,?)',
                           (source,target,json.dumps(old)))
                db.execute('UPDATE exercise_merge_archive SET canonical_id=? WHERE canonical_id=?',(target,source))
                db.execute('UPDATE exercise_source_pages SET exercise_id=? WHERE exercise_id=?',(target,source))
                db.execute('INSERT OR IGNORE INTO exercise_muscles SELECT ?,muscle_id FROM exercise_muscles WHERE exercise_id=?',(target,source))
                db.execute('INSERT OR IGNORE INTO exercise_aliases(exercise_id,historical_name,source_key) SELECT ?,historical_name,source_key FROM exercise_aliases WHERE exercise_id=?',(target,source))
                db.execute('INSERT OR IGNORE INTO exercise_aliases(exercise_id,historical_name,source_key) VALUES (?,?,?)',
                           (target,old['display_name'],old['source_page']))
                # Preserve every set, goal and template position; only retarget exercise identity.
                for table in ('performed_sets','template_exercises','goal_entries','notion_history'):
                    db.execute(f'UPDATE {table} SET exercise_id=? WHERE exercise_id=?',(target,source))
                # Conflicting session choices cannot silently overwrite one another.
                for substitution in db.execute('SELECT * FROM exercise_substitutions WHERE original_exercise_id=?',(source,)).fetchall():
                    conflict = db.execute('SELECT 1 FROM exercise_substitutions WHERE session_id=? AND original_exercise_id=?',(substitution['session_id'],target)).fetchone()
                    if conflict:
                        raise ValueError('Conflicting substitutions require review before merging')
                db.execute('UPDATE exercise_substitutions SET original_exercise_id=? WHERE original_exercise_id=?',(target,source))
                db.execute('UPDATE exercise_substitutions SET substitute_exercise_id=? WHERE substitute_exercise_id=?',(target,source))
                for record in db.execute('SELECT source_key,normalized_json FROM notion_records WHERE normalized_json<>?',('{}',)).fetchall():
                    value=json.loads(record['normalized_json'])
                    if value.get('exercise_id')==source:
                        value['exercise_id']=target
                        db.execute('UPDATE notion_records SET normalized_json=? WHERE source_key=?',(json.dumps(value),record['source_key']))
                for proposal in db.execute('SELECT id,change_json FROM coaching_proposals').fetchall():
                    value=json.loads(proposal['change_json'])
                    if value.get('exercise_id')==source:
                        value['exercise_id']=target
                        db.execute('UPDATE coaching_proposals SET change_json=? WHERE id=?',(json.dumps(value),proposal['id']))
                db.execute('DELETE FROM exercises WHERE id=?',(source,))
                result.append({'old_id':source,'canonical_id':target,'name':primary['display_name'].strip()})
            db.execute('UPDATE exercises SET display_name=?, equipment=?, tracking_mode=? WHERE id=?',
                       (primary['display_name'].strip(),next((r['equipment'] for r in rows if r['equipment']),None),
                        next(iter(modes),'unknown'),target))
    return result
