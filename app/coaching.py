from dataclasses import dataclass
import sqlite3
import json


@dataclass(frozen=True)
class RulesProposal:
    exercise_id: int
    exercise_name: str
    weight_delta: float
    reason: str


def rules_based_proposal(database: sqlite3.Connection, exercise_id: int, increment_limit: float = 2.5) -> RulesProposal:
    exercise = database.execute("SELECT id,display_name,load_increment FROM exercises WHERE id=?", (exercise_id,)).fetchone()
    if not exercise:
        raise ValueError("Unknown exercise")
    if database.execute("SELECT 1 FROM template_exercises WHERE exercise_id=? AND classification='Explosive power'",(exercise_id,)).fetchone():
        return RulesProposal(exercise_id,exercise['display_name'],0,'Prioritize explosiveness, movement quality and bar speed. Confirm technique and bobsleigh fatigue before progressing; do not target failure.')
    recent = database.execute(
        "SELECT COALESCE(f.rpe,p.rpe) AS rpe,p.reps,p.load,p.completed_at FROM performed_sets p "
        "LEFT JOIN set_effort f ON f.performed_set_id=p.id "
        "WHERE p.exercise_id=? AND p.deleted_at IS NULL AND p.set_kind='work' AND p.load IS NOT NULL "
        "ORDER BY p.completed_at DESC LIMIT 5",
        (exercise_id,),
    ).fetchall()
    increment = max(exercise["load_increment"] or increment_limit, 0)
    if len(recent) < 2:
        return RulesProposal(exercise_id, exercise["display_name"], 0, "Baseline needed: fewer than two recent comparable sets")
    if any(row['rpe'] is None for row in recent):
        return RulesProposal(exercise_id, exercise['display_name'], 0, 'Record effort (RPE) for comparable sets before reviewing a load increase')
    average_rpe = sum(row["rpe"] for row in recent) / len(recent)
    delta = increment if average_rpe <= 8 else 0
    if delta:
        reason = "Recent work averaged RPE 8 or lower; available load increment permits a small increase"
    else:
        reason = "Maintain load until effort or rep quality improves"
    return RulesProposal(exercise_id, exercise["display_name"], delta, reason)


def present_proposal(db, row):
    result = dict(row)
    try:
        change = json.loads(row['change_json'])
        context = json.loads(row['context_snapshot'])
        if not isinstance(change, dict) or not isinstance(context, dict): raise ValueError()
    except (ValueError, TypeError):
        change, context = {}, {}
    eid = change.get('exercise_id', context.get('exercise_id'))
    exercise = db.execute('SELECT display_name,units FROM exercises WHERE id=?', (eid,)).fetchone() if isinstance(eid, int) else None
    result['exercise_name'] = exercise['display_name'] if exercise else context.get('exercise', 'Training suggestion')
    units = change.get('units') or context.get('units') or (exercise['units'] if exercise else None)
    delta = change.get('weight_delta')
    if isinstance(delta, (int,float)):
        result['action'] = 'Keep the current load' if delta == 0 else (f"{'Increase' if delta > 0 else 'Reduce'} load by {abs(delta):g} {units or '(unit not recorded)'}")
    else:
        result['action'] = 'Review this suggestion'
    result['reps'] = change.get('reps')
    result['rpe'] = change.get('rpe')
    result['state_label'] = {'valid':'Ready to review','pending':'Ready to review','accepted':'Saved','declined':'Dismissed','invalid':'Unavailable','edited':'Edited'}.get(row['validation_state'], 'Review')
    return result
