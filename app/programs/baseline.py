"""The athlete-approved split. Targets not supplied by the athlete remain NULL."""
import json

from app.programs.muscles import set_muscles
from app.workouts.training import create_split

KEY='phoenix-four-day-v1'
RULES=[
    'Preserve the default exercise selection and order unless the athlete requests or approves a modification.',
    'Adjust volume, intensity and rep ranges for hypertrophy, strength, peaking and deload phases; do not invent a scheduled phase.',
    'Prioritize progression in bench press, squats and deadlifts.',
    'Olympic lifts prioritize explosiveness, movement quality and bar speed, never muscular failure.',
    'Maintain accessory hypertrophy stimulus during strength phases.',
    'Account for bobsleigh training, performance and recovery. Ask about missing sport/recovery information; do not assume readiness.',
    'Use comparable verified workout records for working weights. Unreviewed imported history is not a verified baseline.',
    'Preserve fixed set counts: Upper 1 pec deck/chest fly 1, Lower 1 leg extension 1, Upper 2 pec deck 2. Changes require athlete approval.',
    'Unspecified sets, reps, intensity and working weights are adjustable and initially unset. Suggestions require review; do not silently alter the program.',
]
# Display label, existing canonical name, classification, explicit fixed sets.
DAYS=[
 ('Upper 1 — Strength emphasis',[
  ('Bench press','Bench Press','Primary compound',None),('Weighted pull-ups','Weighted Pull Up','Secondary compound',None),
  ('Pec deck / chest fly','Pec Deck','Isolation',1),('Lateral raises','Lateral Raise','Isolation',None),
  ('Triceps extension','Triceps Extension','Isolation',None),('Incline biceps curls','Incline Biceps Curl','Isolation',None)]),
 ('Lower 1 — Squat emphasis',[
  ('Power cleans','Power Clean','Explosive power',None),('Squats','Barbell Squat','Primary compound',None),
  ('Romanian deadlifts','Romanian Deadlift','Secondary compound',None),('Heavy calf raises','Calf Raise','Accessory',None),
  ('Leg extension','Quad Extension','Isolation',1)]),
 ('Upper 2 — Hypertrophy emphasis',[
  ('Incline dumbbell press','Incline DB Press','Primary compound',None),('Chest-supported machine row','Chest-supported machine row','Secondary compound',None),
  ('Pec deck','Pec Deck','Isolation',2),('Rope face pulls','Rope Face Pull','Accessory',None),
  ('Hammer curls','Hammer Curl','Isolation',None),('JM press','JM Press','Triceps compound',None)]),
 ('Lower 2 — Deadlift emphasis',[
  ('Hang cleans','Hang Clean','Explosive power',None),('Deadlifts','Deadlift','Primary compound',None),
  ('Leg curls','Leg Curl','Isolation',None),('Leg extensions','Quad Extension','Isolation',None),('Calf raises','Calf Raise','Accessory',None)]),
]


def install_baseline(db):
    existing=db.execute('SELECT split_id FROM program_baselines WHERE key=?',(KEY,)).fetchone()
    if existing:
        return existing[0]
    split=create_split(db,'Default four-day split',[day[0] for day in DAYS])
    days=db.execute('SELECT * FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order',(split['id'],)).fetchall()
    for day,(_,items) in zip(days,DAYS):
        for order,(label,name,classification,fixed) in enumerate(items,1):
            stable='chest_supported_machine_row' if name=='Chest-supported machine row' else 'baseline:'+name.lower().replace(' ','_')
            exercise=db.execute('SELECT * FROM exercises WHERE stable_id=? OR lower(trim(display_name))=lower(?) ORDER BY id LIMIT 1',(stable,name)).fetchone()
            if exercise:
                eid=exercise['id']
            else:
                eid=db.execute('INSERT INTO exercises(stable_id,display_name,units) VALUES (?,?,?)',(stable,name,'lb')).lastrowid
            if name=='Chest-supported machine row':
                db.execute('UPDATE exercises SET stable_id=?,equipment=?,tracking_mode=? WHERE id=?',(stable,'Machine','weighted',eid))
                set_muscles(db,eid,['Back'],['Lats','Rhomboids','Middle trapezius','Biceps','Rear deltoids'])
                db.execute('INSERT INTO exercise_details VALUES (?,?,?,?,?) ON CONFLICT(exercise_id) DO UPDATE SET movement=excluded.movement,primary_muscles=excluded.primary_muscles,secondary_muscles=excluded.secondary_muscles,tracking=excluded.tracking',
                    (eid,'Horizontal pull',json.dumps(['Lats','Rhomboids','Middle trapezius']),json.dumps(['Biceps','Rear deltoids']),json.dumps(['Weight','Reps','Sets','RPE','RIR'])))
            db.execute('INSERT INTO template_exercises(split_day_id,exercise_id,exercise_order,target_sets,fixed_sets,classification,label) VALUES (?,?,?,?,?,?,?)',
                (day['id'],eid,order,fixed,fixed,classification,label))
    db.execute('INSERT INTO program_baselines(key,split_id,rules_json) VALUES (?,?,?)',(KEY,split['id'],json.dumps(RULES)))
    return split['id']


def active_split_plan(db):
    rows = db.execute(
        "SELECT s.id AS split_id,s.name AS split_name,d.id AS day_id,d.day_name,d.day_order,d.phase_kind,"
        "t.*,e.display_name "
        "FROM split_templates s JOIN split_days d ON d.split_id=s.id "
        "LEFT JOIN template_exercises t ON t.split_day_id=d.id "
        "LEFT JOIN exercises e ON e.id=t.exercise_id "
        "WHERE s.is_active=1 AND d.day_order>0 ORDER BY d.day_order,t.exercise_order"
    ).fetchall()
    plans = {}
    item_columns = (
        "id", "split_day_id", "exercise_id", "exercise_order", "target_sets",
        "target_reps_min", "target_reps_max", "tempo", "rest_seconds",
        "effort_target", "classification", "fixed_sets", "label", "display_name",
    )
    for row in rows:
        day_id = row["day_id"]
        if day_id not in plans:
            plans[day_id] = {
                "day": {
                    "id": row["split_id"],
                    "name": row["split_name"],
                    "day_id": day_id,
                    "day_name": row["day_name"],
                    "day_order": row["day_order"],
                    "phase_kind": row["phase_kind"],
                },
                "exercises": [],
            }
        if row["id"] is not None:
            plans[day_id]["exercises"].append({
                key: row[key] for key in item_columns
            })
    return list(plans.values())


def program_context(db):
    return {
        "rules": RULES,
        "days": [
            {
                "name": plan["day"]["day_name"],
                "exercises": [
                    {
                        key: item[key] for key in (
                            "exercise_id", "display_name", "label", "classification",
                            "target_sets", "fixed_sets", "target_reps_min",
                            "target_reps_max", "tempo", "effort_target",
                        )
                    }
                    for item in plan["exercises"]
                ],
            }
            for plan in active_split_plan(db)
        ],
    }


def day_items(db,day_id):
    return db.execute('SELECT t.*,e.display_name FROM template_exercises t JOIN exercises e ON e.id=t.exercise_id WHERE t.split_day_id=? ORDER BY t.exercise_order',(day_id,)).fetchall()
