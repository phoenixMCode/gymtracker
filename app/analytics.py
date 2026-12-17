"""Charts and transparent coverage summaries based only on logged workout sets."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import hashlib
import json

from app.phases import local_today, timezone_name
from app.muscle_catalog import MUSCLE_GROUPS, MUSCLE_TO_GROUP

METRICS = {'e1rm': 'Estimated 1RM', 'load': 'Heaviest load', 'reps': 'Best set reps',
           'sets': 'Working sets', 'volume': 'Volume (load Ã— reps)'}
LB_PER_KG = 1 / 0.45359237
VOLUME_CATEGORY_GROUPS = {
    'Chest': ('Chest', 'Serratus anterior'),
    'Abs': ('Abdominals', 'Obliques'),
    'Back': ('Lats', 'Trapezius', 'Rhomboids', 'Spinal erectors'),
    'Arms': ('Biceps', 'Brachialis', 'Forearms', 'Triceps'),
    'Shoulders': ('Front delts', 'Side delts', 'Rear delts', 'Rotator cuff'),
    'Legs': ('Quadriceps', 'Hamstrings', 'Glutes', 'Adductors', 'Calves'),
}
VOLUME_CATEGORY_BY_GROUP = {
    group: category for category, groups in VOLUME_CATEGORY_GROUPS.items() for group in groups
}
VOLUME_CATEGORY_SHADE_BY_GROUP = {
    group: index for groups in VOLUME_CATEGORY_GROUPS.values() for index, group in enumerate(groups)
}


def workout_day(row):
    if row['workout_date']:
        return row['workout_date']
    return datetime.fromisoformat(row['completed_at'].replace('Z', '+00:00')).astimezone(ZoneInfo(timezone_name())).date().isoformat()


def load_in(value, source, target):
    if value is None or source not in ('lb', 'kg'):
        return None
    kg = value * 0.45359237 if source == 'lb' else value
    return kg * LB_PER_KG if target == 'lb' else kg


def logged_sets(db, include_cancelled=False):
    status_filter = "" if include_cancelled else "AND s.status IN ('completed','in_progress') "
    rows = db.execute(
        "SELECT p.*,s.workout_date,s.name AS session_name,s.status,e.display_name,"
        "COALESCE(f.rpe,p.rpe) AS effort FROM performed_sets p JOIN sessions s ON s.id=p.session_id "
        "JOIN exercises e ON e.id=p.exercise_id LEFT JOIN set_effort f ON f.performed_set_id=p.id "
        "WHERE p.deleted_at IS NULL "
        f"{status_filter}"
        "AND p.set_kind IN ('work','drop','failure') ORDER BY p.completed_at,p.id"
    ).fetchall()
    return [{**dict(row), 'date': workout_day(row)} for row in rows]


def exercise_chart(db, exercise_id, metric='e1rm', units='lb', days=84, today=None, rows=None):
    today = today or local_today()
    if metric not in METRICS or units not in ('lb', 'kg') or days not in (28, 84, 0):
        raise ValueError('Invalid chart options')
    source_rows = logged_sets(db) if rows is None else rows
    rows = [r for r in source_rows if r['exercise_id'] == exercise_id and r['set_kind'] == 'work'
            and r['date'] <= today.isoformat()
            and (not days or r['date'] >= (today-timedelta(days=days-1)).isoformat())]
    groups = defaultdict(list)
    for row in rows:
        groups[row['date']].append(row)
    points = []
    for day, sets in sorted(groups.items()):
        loads = [(r, load_in(r['load'], r['units'], units)) for r in sets]
        if metric == 'e1rm':
            values = [load * (1+r['reps']/30) for r, load in loads if load is not None and load > 0 and 2 <= r['reps'] <= 10]
            value = max(values) if values else None
        elif metric == 'load':
            values = [load for _, load in loads if load is not None]
            value = max(values) if values else None
        elif metric == 'volume':
            values = [load*r['reps'] for r, load in loads if load is not None]
            value = sum(values) if values else None
        elif metric == 'reps':
            value = max(r['reps'] for r in sets)
        else:
            value = len(sets)
        if value is not None:
            points.append({'date': day, 'value': round(value, 2)})
    suffix = units if metric in ('e1rm', 'load') else (f'{units}Â·reps' if metric == 'volume' else metric)
    return {'points': points, 'metric': metric, 'label': METRICS[metric], 'units': suffix, 'sets': len(rows)}


# Specific legacy aliases remain readable, but broad regions are not volume buckets.
TAG_GROUPS = {name:{name.casefold(),*(muscle.casefold() for muscle in muscles)} for name,muscles in MUSCLE_GROUPS.items()}
for group,aliases in {
    'Chest':['mid chest','upper chest'], 'Lats':['lats'], 'Trapezius':['traps','middle trapezius'],
    'Rhomboids':['rhomboids'], 'Spinal erectors':['lower back'],
    'Front delts':['front delt'], 'Side delts':['side delt'], 'Rear delts':['rear delt','rear deltoids'],
    'Biceps':['bicep','biceps','bicep long head','bicep short head'], 'Triceps':['tricep','tricep lateral head','tricep long head'],
    'Quadriceps':['quad','quads'], 'Hamstrings':['hamstring'], 'Glutes':['glute'], 'Calves':['calf'],
}.items():
    TAG_GROUPS[group].update(aliases)


def recognized_groups(names):
    names={name.casefold() for name in names}
    return {group for group,aliases in TAG_GROUPS.items() if names & aliases}


def exercise_group_roles(db):
    tags=defaultdict(set)
    for row in db.execute('SELECT em.exercise_id,m.name FROM exercise_muscles em JOIN muscle_groups m ON m.id=em.muscle_id'):
        tags[row['exercise_id']].add(row['name'])
    result={eid:{'primary':recognized_groups(names),'supporting':set(),'reviewed':False} for eid,names in tags.items()}
    for row in db.execute('SELECT exercise_id,primary_muscles,secondary_muscles FROM exercise_details'):
        primary=recognized_groups(json.loads(row['primary_muscles']))
        supporting=recognized_groups(json.loads(row['secondary_muscles']))-primary
        result[row['exercise_id']]={'primary':primary,'supporting':supporting,'reviewed':True}
    return result


RECENCY_GREEN = (46, 174, 104)
RECENCY_YELLOW = (242, 201, 76)
RECENCY_RED = (217, 72, 72)
RECENCY_GREY = '#7b8088'


def recency_color(days_ago):
    if days_ago is None:
        return RECENCY_GREY
    if days_ago <= 3:
        start, end, progress = RECENCY_GREEN, RECENCY_YELLOW, days_ago / 3
    elif days_ago <= 7:
        start, end, progress = RECENCY_YELLOW, RECENCY_RED, (days_ago - 3) / 4
    else:
        return '#' + ''.join(f'{channel:02x}' for channel in RECENCY_RED)
    channels = [round(first + (last - first) * progress) for first, last in zip(start, end)]
    return '#' + ''.join(f'{channel:02x}' for channel in channels)


def muscle_recency(rows, roles, today=None):
    today = today or local_today()
    latest = {}
    for row in rows:
        if (row['status'] != 'completed' or row['set_kind'] != 'work'
                or row['deleted_at'] is not None):
            continue
        trained_on = date.fromisoformat(row['date'])
        if trained_on > today:
            continue
        ordering = (trained_on, row['completed_at'], row['id'])
        for group in roles.get(row['exercise_id'], {}).get('primary', ()):
            if group not in MUSCLE_GROUPS:
                continue
            if group not in latest or ordering > latest[group][0]:
                latest[group] = (ordering, row)
    return {
        group: {
            'last_trained': latest[group][1]['date'] if group in latest else None,
            'days_ago': (today - latest[group][0][0]).days if group in latest else None,
            'exercise': latest[group][1]['display_name'] if group in latest else None,
            'color': recency_color((today - latest[group][0][0]).days) if group in latest else RECENCY_GREY,
        }
        for group in MUSCLE_GROUPS
    }


def exercise_groups(db):
    return {eid:roles['primary'] for eid,roles in exercise_group_roles(db).items()}


def muscle_volume(db, rows=None, roles=None, today=None, days=30):
    today = today or local_today()
    start = today - timedelta(days=days - 1)
    source_rows = logged_sets(db) if rows is None else rows
    roles = exercise_group_roles(db) if roles is None else roles
    totals = defaultdict(int)
    for row in source_rows:
        if row['set_kind'] != 'work' or not start.isoformat() <= row['date'] <= today.isoformat():
            continue
        for group in roles.get(row['exercise_id'], {}).get('primary', ()):
            totals[group] += 1
    total = sum(totals.values())
    groups = []
    for name, count in sorted(totals.items(), key=lambda item: (-item[1], item[0])):
        category_name = VOLUME_CATEGORY_BY_GROUP.get(name, 'Other')
        groups.append({
            'name': name,
            'sets': count,
            'share': count / total if total else 0,
            'category': category_name,
            'shade_index': VOLUME_CATEGORY_SHADE_BY_GROUP.get(name, 0),
        })
    categories = {
        name: {'name': name, 'sets': 0, 'share': 0, 'groups': []}
        for name in VOLUME_CATEGORY_GROUPS
    }
    for index, group in enumerate(groups):
        category_name = group['category']
        category = categories.setdefault(
            category_name,
            {'name': category_name, 'sets': 0, 'share': 0, 'groups': []},
        )
        category['sets'] += group['sets']
        category['groups'].append({**group, 'wheel_index': index})
    for category in categories.values():
        category['share'] = category['sets'] / total if total else 0
    return {
        'days': days,
        'start': start.isoformat(),
        'end': today.isoformat(),
        'total': total,
        'groups': groups,
        'categories': list(categories.values()),
    }


def training_snapshot(db, end=None, rows=None, roles=None):
    end = end or local_today()
    start = end-timedelta(days=13)
    midpoint = end-timedelta(days=6)
    source_rows = logged_sets(db) if rows is None else rows
    rows = [r for r in source_rows if start.isoformat() <= r['date'] <= end.isoformat()]
    roles = exercise_group_roles(db) if roles is None else roles
    mapping = {eid:role['primary'] for eid,role in roles.items()}
    supporting_map = {eid:role['supporting'] for eid,role in roles.items()}
    planned = {r[0] for r in db.execute('SELECT t.exercise_id FROM template_exercises t JOIN split_days d ON d.id=t.split_day_id JOIN split_templates s ON s.id=d.split_id WHERE s.is_active=1')}
    group_names = set().union(*(mapping.get(eid, set()) for eid in planned | {r['exercise_id'] for r in rows})) if planned or rows else set()
    target_groups = set(group_names)
    group_names |= set().union(*(supporting_map.get(r['exercise_id'],set()) for r in rows)) if rows else set()
    totals = {g: {'name':g, 'previous':0, 'recent':0, 'supporting':0, 'targeted':g in target_groups} for g in group_names}
    daily = {(start+timedelta(days=i)).isoformat():0 for i in range(14)}
    untagged = set()
    unknown_load = 0
    volume = 0
    for r in rows:
        daily[r['date']] += 1
        groups = mapping.get(r['exercise_id'], set())
        if not groups: untagged.add(r['display_name'])
        for group in groups:
            totals[group]['recent' if r['date'] >= midpoint.isoformat() else 'previous'] += 1
        for group in supporting_map.get(r['exercise_id'],set()):
            totals[group]['supporting'] += 1
        load = load_in(r['load'], r['units'], 'lb')
        if load is None: unknown_load += 1
        else: volume += load*r['reps']
    muscles = sorted(totals.values(), key=lambda r:(r['recent']+r['previous'], r['name']))
    for muscle in muscles:
        muscle['total'] = muscle['recent']+muscle['previous']
    sessions = len({r['session_id'] for r in rows})
    active = db.execute("SELECT id,name FROM sessions WHERE status='in_progress' ORDER BY started_at DESC LIMIT 1").fetchone()
    return {'start': start.isoformat(), 'end': end.isoformat(), 'sessions': sessions, 'sets':len(rows),
            'volume':round(volume), 'unknown_load':unknown_load, 'muscles':muscles,
            'untagged':sorted(untagged), 'unreviewed_roles':len({r['exercise_id'] for r in rows if not roles.get(r['exercise_id'],{}).get('reviewed')}), 'untagged_plan': len([eid for eid in planned if not mapping.get(eid)]),
            'daily':[{'date':d,'value':n} for d,n in daily.items()],
            'active':dict(active) if active else None,
            'fingerprint':hashlib.sha256(json.dumps({'rows':rows,'role_version':2,'mapping':{str(k):sorted(v) for k,v in mapping.items()},'supporting':{str(k):sorted(v) for k,v in supporting_map.items()},'planned':sorted(planned)},sort_keys=True).encode()).hexdigest()}


def weekly_review(db, today=None, snapshot=None, rows=None, roles=None):
    """One rolling review per local calendar week; corrected source records refresh it."""
    today = today or local_today()
    week = (today-timedelta(days=today.weekday())).isoformat()
    existing = db.execute('SELECT * FROM weekly_reviews WHERE week_start=?',(week,)).fetchone()
    as_of = date.fromisoformat(existing['as_of']) if existing else today
    if snapshot is not None and snapshot['end'] == as_of.isoformat():
        snapshot = snapshot
    else:
        snapshot = training_snapshot(db, as_of, rows=rows, roles=roles)
    if existing and existing['source_hash'] == snapshot['fingerprint']:
        return json.loads(existing['content_json'])
    focuses = []
    if snapshot['sets'] == 0:
        headline = 'Build a baseline this week'
        focuses.append('Log your working sets across your chosen split days. There are no logged working sets in this review window yet.')
    else:
        headline = 'Your focus for the week'
        focuses.append(f"You logged {snapshot['sets']} working sets across {snapshot['sessions']} workouts in the last 14 days.")
        zero = [m['name'] for m in snapshot['muscles'] if m['total']==0 and m['targeted']]
        if zero:
            focuses.append('Check your plan for '+', '.join(zero[:4])+': no primary-target sets were logged for these groups. If those sessions were missed, consider them when choosing your next split day.')
        lower = [m for m in snapshot['muscles'] if m['recent'] < m['previous']]
        if lower:
            m = max(lower,key=lambda m:m['previous']-m['recent'])
            focuses.append(f"{m['name']} primary-target coverage fell from {m['previous']} to {m['recent']} sets between the two weeks. Check whether that reflects your plan, a deload, or an unlogged workout before adding volume.")
        if snapshot['sessions'] < 4:
            focuses.append('The logged sample is still small. Build a few comparable workouts before treating a trend as a plateau.')
        focuses.append('For the next week, compare the same exercises at similar reps and effort. Record RPE or RIR so load changes can be reviewed with your recovery and bobsleigh training in mind.')
    if snapshot['untagged'] or snapshot['untagged_plan']:
        focuses.append('Some exercises are missing muscle tags. Fill those in under Program before treating muscle coverage as complete.')
    review = {'week':week, 'as_of':as_of.isoformat(), 'next_due':(date.fromisoformat(week)+timedelta(days=7)).isoformat(),
              'headline':headline, 'focuses':focuses, 'start':snapshot['start'], 'end':snapshot['end']}
    db.execute('INSERT INTO weekly_reviews(week_start,as_of,source_hash,content_json) VALUES(?,?,?,?) ON CONFLICT(week_start) DO UPDATE SET source_hash=excluded.source_hash,content_json=excluded.content_json',
               (week,as_of.isoformat(),snapshot['fingerprint'],json.dumps(review)))
    return review
