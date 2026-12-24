"""Reviewed exercise metadata. Roles describe major targets/support, not equal stimulus."""
import json

from app.programs.muscles import set_muscles

MUSCLE_GROUPS = {
    'Quadriceps': ['Rectus femoris', 'Vastus lateralis', 'Vastus medialis', 'Vastus intermedius'],
    'Hamstrings': ['Biceps femoris (long head)', 'Biceps femoris (short head)', 'Semitendinosus', 'Semimembranosus'],
    'Glutes': ['Gluteus maximus', 'Gluteus medius', 'Gluteus minimus'],
    'Adductors': ['Adductor magnus', 'Adductor longus', 'Adductor brevis'],
    'Calves': ['Gastrocnemius', 'Soleus'],
    'Chest': ['Pectoralis major (sternal fibers)', 'Pectoralis major (clavicular fibers)'],
    'Lats': ['Latissimus dorsi', 'Teres major'],
    'Trapezius': ['Upper trapezius', 'Middle trapezius', 'Lower trapezius'],
    'Rhomboids': ['Rhomboid major', 'Rhomboid minor'],
    'Spinal erectors': ['Erector spinae'],
    'Front delts': ['Anterior deltoid'],
    'Side delts': ['Lateral deltoid'],
    'Rear delts': ['Posterior deltoid'],
    'Biceps': ['Biceps brachii (long head)', 'Biceps brachii (short head)'],
    'Brachialis': ['Brachialis'],
    'Forearms': ['Brachioradialis', 'Wrist flexors', 'Wrist extensors'],
    'Triceps': ['Triceps brachii (long head)', 'Triceps brachii (lateral head)', 'Triceps brachii (medial head)'],
    'Abdominals': ['Rectus abdominis', 'Transversus abdominis'],
    'Obliques': ['Internal oblique', 'External oblique'],
    'Rotator cuff': ['Supraspinatus', 'Infraspinatus', 'Teres minor', 'Subscapularis'],
    'Serratus anterior': ['Serratus anterior'],
}
MUSCLE_TO_GROUP = {muscle.casefold(): group for group,muscles in MUSCLE_GROUPS.items() for muscle in muscles}
SOURCES = [
    'https://www.nasm.org/workout-exercise-guidance',
    'https://www.nasm.org/resource-center/exercise-library/barbell-bench-press',
    'https://www.nasm.org/resource-center/blog/training/the-biomechanics-of-the-lat-pulldown-muscles-grip-and-form',
    'https://www.acefitness.org/continuing-education/certified/may-2025/8865/the-ace-do-it-better-series-the-romanian-deadlift/',
    'https://www.ncbi.nlm.nih.gov/mesh?Cmd=DetailsSearch&Term=%22Quadriceps+Muscle%22%5BMeSH+Terms%5D',
    'https://www.ncbi.nlm.nih.gov/sites/books/NBK546688/',
]
QUADS = MUSCLE_GROUPS['Quadriceps']
HAMS = [m for m in MUSCLE_GROUPS['Hamstrings'] if 'short head' not in m]
PEC = MUSCLE_GROUPS['Chest']
BICEPS = MUSCLE_GROUPS['Biceps']
TRICEPS = MUSCLE_GROUPS['Triceps']
RHOMBOIDS = MUSCLE_GROUPS['Rhomboids']
CORE = ['Rectus abdominis','Transversus abdominis','Internal oblique','External oblique']
ROW_PRIMARY = ['Latissimus dorsi','Teres major','Middle trapezius']+RHOMBOIDS
PULL_SUPPORT = BICEPS+['Brachialis','Brachioradialis','Posterior deltoid','Lower trapezius','Wrist flexors']


def profile(movement, primary, secondary=(), notes=''):
    return {'movement':movement,'primary':list(dict.fromkeys(primary)),
            'secondary':[m for m in dict.fromkeys(secondary) if m not in primary], 'notes':notes}


PROFILES = {
    'rdl': profile('Hip hinge', HAMS+['Gluteus maximus'], ['Erector spinae','Adductor magnus','Latissimus dorsi','Upper trapezius','Wrist flexors']+CORE,
                   'Hip-extension targets separated from trunk/grip stabilizers. Short-head biceps femoris does not cross the hip.'),
    'deadlift': profile('Conventional deadlift', QUADS+HAMS+['Gluteus maximus'], ['Erector spinae','Adductor magnus','Latissimus dorsi','Upper trapezius','Wrist flexors']+CORE,
                        'Conventional technique assumed. Spinal erectors sustain substantial isometric work, shown as supporting rather than omitted.'),
    'squat': profile('Squat', QUADS+['Gluteus maximus'], ['Adductor magnus','Erector spinae','Gluteus medius']+HAMS+CORE),
    'hack': profile('Supported squat', QUADS+['Gluteus maximus'], ['Adductor magnus','Gluteus medius']),
    'leg_press': profile('Leg press', QUADS+['Gluteus maximus'], ['Adductor magnus'], 'Depth and foot placement change relative emphasis; hamstrings are not counted as a primary target.'),
    'leg_extension': profile('Knee extension', QUADS),
    'leg_curl': profile('Knee flexion', MUSCLE_GROUPS['Hamstrings'], ['Gastrocnemius']),
    'standing_calf': profile('Straight-knee plantar flexion', ['Gastrocnemius','Soleus'], [], 'Both calf muscles contribute; gastrocnemius emphasis with a straighter knee.'),
    'seated_calf': profile('Bent-knee plantar flexion', ['Soleus'], ['Gastrocnemius'], 'Bent-knee calf raise emphasizes soleus; gastrocnemius contribution is reduced, not absent.'),
    'split_squat': profile('Single-leg squat / lunge', QUADS+['Gluteus maximus'], ['Adductor magnus','Gluteus medius','Gluteus minimus','Erector spinae']+HAMS+CORE),
    'clean': profile('Explosive hip and knee extension / clean', QUADS+['Gluteus maximus','Gastrocnemius','Soleus','Upper trapezius'], HAMS+['Erector spinae','Anterior deltoid','Wrist flexors']+CORE,
                     'Explosive lift, not an isolation movement. Coverage counts participation, not an equivalent hypertrophy dose; no failure target implied.'),
    'jump': profile('Loaded jump', QUADS+['Gluteus maximus','Gastrocnemius','Soleus'], HAMS+['Erector spinae','Upper trapezius','Wrist flexors']+CORE,
                    'Explosive participation; a jump set is not an equivalent hypertrophy dose to a controlled lifting set.'),
    'pulldown': profile('Vertical pull', ['Latissimus dorsi','Teres major'], PULL_SUPPORT+RHOMBOIDS),
    'pullover': profile('Straight-arm shoulder extension', ['Latissimus dorsi','Teres major'], PEC+['Triceps brachii (long head)','Serratus anterior'],
                        'Lat-focused execution assumed from existing exercise tags. Pullover technique and range can shift chest involvement.'),
    'lat_around': profile('Single-arm lat shoulder adduction / extension', ['Latissimus dorsi','Teres major'], BICEPS+['Brachialis','Posterior deltoid']+CORE,
                          'Based on the named lat pull-around. Exact elbow path and cable setup can change assistance.'),
    'row': profile('Horizontal pull', ROW_PRIMARY, PULL_SUPPORT+['Erector spinae']+CORE,
                   'General row pattern; elbow path changes lat versus upper-back emphasis.'),
    'supported_row': profile('Chest-supported horizontal pull', ROW_PRIMARY, PULL_SUPPORT,
                             'Chest support reduces trunk stabilization demand; no primary spinal-erector set credit.'),
    'bench': profile('Horizontal press', PEC, TRICEPS+['Anterior deltoid','Serratus anterior']),
    'incline_press': profile('Incline press', ['Pectoralis major (clavicular fibers)'], ['Pectoralis major (sternal fibers)','Anterior deltoid']+TRICEPS,
                             'Upper-chest emphasis, not isolation of one region. Bench angle changes deltoid contribution.'),
    'pushup': profile('Horizontal bodyweight press', PEC, TRICEPS+['Anterior deltoid','Serratus anterior']+CORE),
    'dip': profile('Dip', ['Pectoralis major (sternal fibers)']+TRICEPS, ['Anterior deltoid','Pectoralis major (clavicular fibers)'],
                   'Chest and triceps are both primary; torso lean changes their relative emphasis.'),
    'fly': profile('Shoulder horizontal adduction', PEC, ['Anterior deltoid']),
    'incline_fly': profile('Incline shoulder horizontal adduction', ['Pectoralis major (clavicular fibers)'], ['Pectoralis major (sternal fibers)','Anterior deltoid']),
    'lateral': profile('Shoulder abduction', ['Lateral deltoid'], ['Supraspinatus','Upper trapezius','Lower trapezius','Serratus anterior']),
    'shoulder_press': profile('Overhead press', ['Anterior deltoid','Lateral deltoid'], TRICEPS+['Upper trapezius','Lower trapezius','Serratus anterior']),
    'rear_fly': profile('Shoulder horizontal abduction', ['Posterior deltoid'], RHOMBOIDS+['Middle trapezius','Infraspinatus','Teres minor']),
    'face_pull': profile('High row with external rotation', ['Posterior deltoid','Middle trapezius','Infraspinatus','Teres minor']+RHOMBOIDS, BICEPS+['Brachialis','Lower trapezius'],
                         'External-rotation component assumed for the rope face pull.'),
    'upright': profile('Upright row / shoulder abduction', ['Lateral deltoid','Upper trapezius'], BICEPS+['Brachialis','Supraspinatus']),
    'curl': profile('Supinated elbow flexion', BICEPS+['Brachialis'], ['Brachioradialis','Wrist flexors'],
                    'Both biceps heads contribute; grip/shoulder position can bias loading but does not isolate one head.'),
    'hammer': profile('Neutral-grip elbow flexion', BICEPS+['Brachialis','Brachioradialis'], ['Wrist flexors','Wrist extensors'],
                      'Neutral-grip curl includes brachialis and brachioradialis, not only one biceps head.'),
    'triceps': profile('Elbow extension', TRICEPS, [], 'All three triceps heads extend the elbow. Shoulder position changes long-head length and emphasis.'),
    'jm': profile('JM press / elbow extension', TRICEPS, ['Pectoralis major (sternal fibers)','Anterior deltoid'], 'Triceps-dominant press/extension hybrid; exact bar path affects assistance.'),
    'crunch': profile('Trunk flexion', ['Rectus abdominis'], ['Internal oblique','External oblique','Transversus abdominis']),
    'twist_crunch': profile('Trunk flexion with rotation', ['Rectus abdominis','Internal oblique','External oblique'], ['Transversus abdominis']),
}

# Explicit audited names; gym/location variants keep separate identities and histories.
NAME_PROFILES = {}
def register(key, names):
    for name in names:
        NAME_PROFILES[name.strip().casefold()] = key

register('rdl',['Romanian Deadlift'])
register('deadlift',['Deadlift'])
register('standing_calf',['Standing Calf machine','Press calf raise','Calf Raise'])
register('seated_calf',['Seated Calf Raise'])
register('leg_press',['Leg Press'])
register('leg_curl',['Seated Leg Curl','Seated Leg Curl KF','Lying Leg Curl @ House','Leg Curl'])
register('leg_extension',['Quad Extension','Quad Extension KF','Plate Leg Extension'])
register('squat',['Barbell Squat','Heel on Plate Squat','5s ecc bb bsquat'])
register('hack',['Smith Machine Hack Squat','Plate Hack Squat','Hack Squat @ house'])
register('split_squat',['DB Bulgarian Split','Lunges w/ DB'])
register('clean',['Power Clean','Hang Clean'])
register('jump',['Trap Bar Jump'])
register('pulldown',['Lat Pulldown','Pull Up','Weighted Pull Up'])
register('pullover',['Bar Pullover','Pullover'])
register('lat_around',['Single Arm Lat pull around'])
register('row',['Barbell Row','Row Machine','Cable Low Row','Cable Row'])
register('supported_row',['T-Bar Row (chest supported)','Chest-supported machine row'])
register('bench',['Chest Press','Bench Press'])
register('incline_press',['Incline DB Press','Incline Smith Bench','Plate Loaded Incline Press','Incline Smith Bench KF'])
register('pushup',['Deep Push Up'])
register('dip',['Dip','Weighted Dip'])
register('fly',['Pec Deck KF','Pec Deck TRENT','Pec Deck','Cable Fly'])
register('incline_fly',['Seated Incline Fly'])
register('lateral',['Cable Lateral Raise','Lateral Raise'])
register('shoulder_press',['DB Shoulder Press','Plate Loaded Shoulder Press','Seated Military Press'])
register('rear_fly',['Rear Delt Fly'])
register('face_pull',['Rope Face Pull'])
register('upright',['Upright Row'])
register('curl',['Baysian Curl','Preacher Curl','Plate Preacher Curl','Bayesian Curls House','Pinky Up Curl','Incline Biceps Curl'])
register('hammer',['Hammer Curl','Rope Hammer Curl','Preacher Hammer curl','Hammer Curl w arm support'])
register('triceps',['Skull crusher','Tricep Pushdown','Rope Pushdown','Single arm extension','Dual Extension KF','Triceps Extension'])
register('jm',['JM Press Smith','JM press KF','JM Press'])
register('crunch',['Cable Crunch'])
register('twist_crunch',['Weighted Twist Crunch'])


def groups_for(muscles):
    return sorted({MUSCLE_TO_GROUP[m.casefold()] for m in muscles if m.casefold() in MUSCLE_TO_GROUP})


def save_roles(db, exercise_id, primary, secondary, movement='User-defined exercise', notes='', status='reviewed', sources=()):
    primary = list(dict.fromkeys(m.strip() for m in primary if m.strip()))
    secondary = [m for m in dict.fromkeys(m.strip() for m in secondary if m.strip()) if m not in primary]
    if any(m.casefold() not in MUSCLE_TO_GROUP for m in primary+secondary):
        raise ValueError('Choose specific muscles from the muscle list')
    if not primary:
        raise ValueError('Select at least one primary muscle')
    set_muscles(db,exercise_id,groups_for(primary+secondary),primary+secondary)
    existing=db.execute('SELECT tracking FROM exercise_details WHERE exercise_id=?',(exercise_id,)).fetchone()
    tracking=existing['tracking'] if existing else json.dumps(['Weight','Reps','Sets','RPE','RIR'])
    db.execute('INSERT INTO exercise_details VALUES(?,?,?,?,?) ON CONFLICT(exercise_id) DO UPDATE SET movement=excluded.movement,primary_muscles=excluded.primary_muscles,secondary_muscles=excluded.secondary_muscles',
               (exercise_id,movement,json.dumps(primary),json.dumps(secondary),tracking))
    db.execute('INSERT INTO exercise_tag_reviews(exercise_id,status,notes,sources_json) VALUES(?,?,?,?) ON CONFLICT(exercise_id) DO UPDATE SET status=excluded.status,notes=excluded.notes,sources_json=excluded.sources_json,reviewed_at=strftime(\'%Y-%m-%dT%H:%M:%fZ\',\'now\')',
               (exercise_id,status,notes,json.dumps(list(sources))))


def apply_catalog(db):
    """Explicit maintenance operation, never run automatically over later user edits."""
    report={'tagged':[],'needs_name':[],'unmatched':[]}
    for row in db.execute('SELECT * FROM exercises WHERE archived_at IS NULL ORDER BY id').fetchall():
        name=row['display_name'].strip()
        if 'Enter Exercise Name' in name:
            set_muscles(db,row['id'],[],[])
            db.execute('DELETE FROM exercise_details WHERE exercise_id=?',(row['id'],))
            db.execute("INSERT INTO exercise_tag_reviews(exercise_id,status,notes,sources_json) VALUES(?,'needs_name',?,'[]') ON CONFLICT(exercise_id) DO UPDATE SET status=excluded.status,notes=excluded.notes,sources_json=excluded.sources_json",(row['id'],'Imported placeholder. Name the exercise before assigning anatomy or counting muscle coverage.'))
            report['needs_name'].append({'id':row['id'],'name':name})
            continue
        key=NAME_PROFILES.get(name.casefold())
        if not key:
            report['unmatched'].append({'id':row['id'],'name':name})
            continue
        data=PROFILES[key]
        notes=data['notes'] or 'Standard execution assumed from the exercise name. Primary and supporting roles are approximate, not measured muscle stimulus.'
        save_roles(db,row['id'],data['primary'],data['secondary'],data['movement'],notes,sources=SOURCES)
        report['tagged'].append({'id':row['id'],'name':name,'profile':key,'primary':data['primary'],'supporting':data['secondary']})
    return report
