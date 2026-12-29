"""Account-scoped exercise search terms shared by the Program screens."""


def exercise_search_index(db):
    from app.programs.muscles import muscle_map

    muscles = muscle_map(db)
    aliases = {}
    for row in db.execute('SELECT exercise_id,historical_name FROM exercise_aliases ORDER BY id'):
        aliases.setdefault(row['exercise_id'], []).append(row['historical_name'])
    result = []
    for row in db.execute('SELECT id,display_name,equipment,source_label,archived_at FROM exercises ORDER BY display_name,id'):
        tags = muscles.get(row['id'], {'group': [], 'focus': []})
        terms = [row['display_name'], row['equipment'], row['source_label'],
                 *tags['group'], *tags['focus'], *aliases.get(row['id'], [])]
        result.append({'id': row['id'], 'display_name': row['display_name'],
                       'archived_at': row['archived_at'],
                       'search_text': ' '.join(str(term) for term in terms if term)})
    return result
