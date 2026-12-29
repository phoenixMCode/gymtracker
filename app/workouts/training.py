import sqlite3
import uuid
from datetime import UTC, datetime

from app.programs.phases import stamp_session


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def list_exercises(database: sqlite3.Connection) -> list[sqlite3.Row]:
    return database.execute("SELECT * FROM exercises WHERE archived_at IS NULL ORDER BY display_name").fetchall()


def add_session_exercise(database: sqlite3.Connection, session_id: int, exercise_id: int) -> None:
    session = database.execute("SELECT * FROM sessions WHERE id=? AND status='in_progress'", (session_id,)).fetchone()
    if not session:
        raise ValueError('Choose an active workout first')
    exercise = database.execute('SELECT * FROM exercises WHERE id=? AND archived_at IS NULL', (exercise_id,)).fetchone()
    if not exercise or 'Enter Exercise Name' in exercise['display_name']:
        raise ValueError('Choose a named exercise from the library')
    planned = {r[0] for r in database.execute('SELECT exercise_id FROM template_exercises WHERE split_day_id=?',(session['split_day_id'],))}
    substitutions = {r['original_exercise_id']:r['substitute_exercise_id'] for r in database.execute('SELECT * FROM exercise_substitutions WHERE session_id=?',(session_id,))}
    if exercise_id in {substitutions.get(eid,eid) for eid in planned}:
        return
    database.execute('INSERT OR IGNORE INTO session_exercises(session_id,exercise_id) VALUES(?,?)', (session_id,exercise_id))


def list_active_splits(database: sqlite3.Connection) -> list[sqlite3.Row]:
    return database.execute(
        "SELECT s.id, s.name, d.id AS day_id, d.day_name, d.day_order, d.phase_kind "
        "FROM split_templates s JOIN split_days d ON d.split_id=s.id "
        "WHERE s.is_active=1 AND d.day_order>0 ORDER BY d.day_order"
    ).fetchall()


def get_or_create_session(database: sqlite3.Connection, split_day_id: int | None) -> sqlite3.Row:
    row = database.execute(
        "SELECT * FROM sessions WHERE status='in_progress' AND "
        "(split_day_id=? OR (? IS NULL AND split_day_id IS NULL)) "
        "ORDER BY started_at DESC LIMIT 1",
        (split_day_id, split_day_id),
    ).fetchone()
    if row:
        stamp_session(database,row['id'])
        return database.execute('SELECT * FROM sessions WHERE id=?',(row['id'],)).fetchone()

    return create_session(database, split_day_id)


def create_session(
    database: sqlite3.Connection,
    split_day_id: int | None = None,
    name: str | None = None,
) -> sqlite3.Row:
    if name is None:
        name = "Workout"
        if split_day_id is not None:
            name_row = database.execute(
                "SELECT day_name FROM split_days WHERE id=?", (split_day_id,)
            ).fetchone()
            if name_row:
                name = name_row["day_name"]
    now = utc_now()
    cursor = database.execute(
        "INSERT INTO sessions(stable_id,name,split_day_id,status,planned_at,started_at) "
        "VALUES(?,?,?,?,?,?)",
        (str(uuid.uuid4()), name, split_day_id, "in_progress", now, now),
    )
    stamp_session(database,cursor.lastrowid)
    return database.execute("SELECT * FROM sessions WHERE id=?", (cursor.lastrowid,)).fetchone()


def add_exercise(database: sqlite3.Connection, name: str, units: str = "kg") -> sqlite3.Row:
    cursor = database.execute(
        "INSERT INTO exercises(stable_id,display_name,units) VALUES(?,?,?)",
        (str(uuid.uuid4()), name.strip(), units),
    )
    return database.execute("SELECT * FROM exercises WHERE id=?", (cursor.lastrowid,)).fetchone()


def create_split(database: sqlite3.Connection, name: str, day_names: list[str]) -> sqlite3.Row:
    now = utc_now()
    database.execute("UPDATE split_templates SET is_active=0 WHERE is_active=1")
    split = database.execute(
        "INSERT INTO split_templates(name,is_active,effective_at) VALUES(?,1,?)",
        (name.strip(), now),
    )
    split_id = split.lastrowid
    for order, day_name in enumerate(day_names, start=1):
        if day_name.strip():
            database.execute(
                "INSERT INTO split_days(split_id,day_name,day_order) VALUES(?,?,?)",
                (split_id, day_name.strip(), order),
            )
    return database.execute("SELECT * FROM split_templates WHERE id=?", (split_id,)).fetchone()


def log_set(
    database: sqlite3.Connection,
    session_id: int,
    exercise_id: int,
    reps: float,
    load: float | None,
    units: str,
    idempotency_key: str,
    set_kind: str = "work",
) -> tuple[sqlite3.Row, bool]:
    existing = database.execute(
        "SELECT * FROM performed_sets WHERE session_id=? AND idempotency_key=?",
        (session_id, idempotency_key),
    ).fetchone()
    if existing:
        if existing["deleted_at"] is not None:
            raise ValueError("Idempotency key has already been used")
        return existing, False

    session = database.execute("SELECT id,status FROM sessions WHERE id=?", (session_id,)).fetchone()
    exercise = database.execute("SELECT id FROM exercises WHERE id=?", (exercise_id,)).fetchone()
    if not session or session["status"] != "in_progress":
        raise ValueError("Session is not active")
    if not exercise:
        raise ValueError("Exercise does not exist")

    order_row = database.execute(
        "SELECT COALESCE(MAX(set_order),0)+1 AS next_order FROM performed_sets WHERE session_id=? AND deleted_at IS NULL",
        (session_id,),
    ).fetchone()
    cursor = database.execute(
        "INSERT INTO performed_sets(stable_id,session_id,exercise_id,set_order,reps,load,units,set_kind,idempotency_key) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), session_id, exercise_id, order_row["next_order"], reps, load, units, set_kind, idempotency_key),
    )
    return database.execute("SELECT * FROM performed_sets WHERE id=?", (cursor.lastrowid,)).fetchone(), True


def undo_last_set(database: sqlite3.Connection, session_id: int) -> bool:
    row = database.execute(
        "SELECT id FROM performed_sets WHERE session_id=? AND deleted_at IS NULL ORDER BY set_order DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    if not row:
        return False
    database.execute(
        "UPDATE performed_sets SET deleted_at=? WHERE id=?", (utc_now(), row["id"])
    )
    return True


def complete_session(database: sqlite3.Connection, session_id: int) -> bool:
    row = database.execute("SELECT id,status FROM sessions WHERE id=?", (session_id,)).fetchone()
    if not row or row["status"] != "in_progress":
        return False
    database.execute(
        "UPDATE sessions SET status='completed', completed_at=? WHERE id=?",
        (utc_now(), session_id),
    )
    return True


def reopen_session(database: sqlite3.Connection, session_id: int) -> None:
    row = database.execute('SELECT status FROM sessions WHERE id=?', (session_id,)).fetchone()
    if not row:
        raise ValueError('Workout not found')
    if row['status'] not in ('completed', 'in_progress'):
        raise ValueError('This workout cannot be continued')
    database.execute("UPDATE sessions SET status='in_progress',completed_at=NULL WHERE id=?", (session_id,))
    database.execute('DELETE FROM session_totals WHERE session_id=?', (session_id,))


def delete_session(database: sqlite3.Connection, session_id: int) -> None:
    # Foreign keys remove its sets, effort, substitutions and totals, while retaining video files.
    database.execute('DELETE FROM sessions WHERE id=?', (session_id,))


def edit_last_set(database: sqlite3.Connection, session_id: int, reps: float, load: float | None, units: str) -> bool:
    if reps < 0 or (load is not None and load < 0):
        raise ValueError("Reps and load must be non-negative")
    row = database.execute(
        "SELECT id FROM performed_sets WHERE session_id=? AND deleted_at IS NULL ORDER BY set_order DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    if not row:
        return False
    database.execute(
        "UPDATE performed_sets SET reps=?, load=?, units=? WHERE id=?",
        (reps, load, units, row["id"]),
    )
    return True


def assign_template_exercise(database: sqlite3.Connection, split_day_id: int, exercise_id: int, target_sets: int, target_reps_min: int, target_reps_max: int) -> sqlite3.Row:
    if target_sets < 1 or target_reps_min < 1 or target_reps_max < target_reps_min:
        raise ValueError("Invalid template targets")
    if not database.execute("SELECT id FROM split_days WHERE id=?", (split_day_id,)).fetchone():
        raise ValueError("Split day does not exist")
    if not database.execute("SELECT id FROM exercises WHERE id=?", (exercise_id,)).fetchone():
        raise ValueError("Exercise does not exist")
    order_row = database.execute(
        "SELECT COALESCE(MAX(exercise_order),0)+1 AS next_order FROM template_exercises WHERE split_day_id=?",
        (split_day_id,),
    ).fetchone()
    cursor = database.execute(
        "INSERT INTO template_exercises(split_day_id,exercise_id,exercise_order,target_sets,target_reps_min,target_reps_max) "
        "VALUES(?,?,?,?,?,?)",
        (split_day_id, exercise_id, order_row["next_order"], target_sets, target_reps_min, target_reps_max),
    )
    return database.execute("SELECT * FROM template_exercises WHERE id=?", (cursor.lastrowid,)).fetchone()


def recommended_set(database: sqlite3.Connection, exercise_id: int) -> dict:
    exercise = database.execute("SELECT load_increment,units FROM exercises WHERE id=?", (exercise_id,)).fetchone()
    if not exercise:
        return {"reps": 8, "load": None, "units": "kg", "reason": "Set a baseline"}
    recent = database.execute(
        "SELECT ps.reps,ps.load,se.rpe FROM performed_sets ps "
        "LEFT JOIN set_effort se ON se.performed_set_id=ps.id "
        "WHERE ps.exercise_id=? AND ps.deleted_at IS NULL "
        "AND ps.set_kind='work' AND ps.load IS NOT NULL ORDER BY ps.completed_at DESC LIMIT 5",
        (exercise_id,),
    ).fetchall()
    if not recent:
        return {"reps": 8, "load": None, "units": exercise["units"], "reason": "Set a baseline"}
    latest = recent[0]
    rpe = latest["rpe"] if latest["rpe"] is not None else 8
    increment = exercise["load_increment"] or 2.5
    if rpe <= 7:
        load = latest["load"] + increment
        reps = max(6, round(latest["reps"]))
        reason = "Effort was manageable; small increment"
    elif rpe >= 9:
        load = max(0, latest["load"] - increment)
        reps = max(4, round(latest["reps"] - 1))
        reason = "Effort was high; back off slightly"
    else:
        load = latest["load"]
        reps = round(latest["reps"])
        reason = "Match the most recent comparable set"
    return {"reps": reps, "load": round(load / increment) * increment if increment > 0 else load, "units": exercise["units"], "reason": reason}


def record_body_weight(database: sqlite3.Connection, weight: float, units: str, measured_at: str) -> sqlite3.Row:
    if weight <= 0:
        raise ValueError("Body weight must be positive")
    cursor = database.execute(
        "INSERT INTO body_weight_entries(weight,units,measured_at) VALUES(?,?,?)",
        (weight, units, measured_at),
    )
    return database.execute("SELECT * FROM body_weight_entries WHERE id=?", (cursor.lastrowid,)).fetchone()


def body_weight_history(database: sqlite3.Connection) -> list[sqlite3.Row]:
    return database.execute(
        "SELECT * FROM body_weight_entries ORDER BY measured_at DESC LIMIT 30"
    ).fetchall()


def record_set_effort(database: sqlite3.Connection, performed_set_id: int, rpe: float | None, rir: float | None) -> None:
    if rpe is not None and not 1 <= rpe <= 10:
        raise ValueError("RPE must be between 1 and 10")
    if rir is not None and not 0 <= rir <= 10:
        raise ValueError("RIR must be between 0 and 10")
    database.execute(
        "INSERT INTO set_effort(performed_set_id,rpe,rir,updated_at) VALUES(?,?,?,?) "
        "ON CONFLICT(performed_set_id) DO UPDATE SET rpe=excluded.rpe,rir=excluded.rir,updated_at=excluded.updated_at",
        (performed_set_id, rpe, rir, utc_now()),
    )


def substitute_exercise(database: sqlite3.Connection, session_id: int, original_id: int, substitute_id: int) -> None:
    if original_id == substitute_id:
        raise ValueError("Substitute exercise must differ")
    for exercise_id in (original_id, substitute_id):
        if not database.execute("SELECT id FROM exercises WHERE id=?", (exercise_id,)).fetchone():
            raise ValueError("Exercise does not exist")
    database.execute(
        "INSERT INTO exercise_substitutions(session_id,original_exercise_id,substitute_exercise_id) VALUES(?,?,?) "
        "ON CONFLICT(session_id,original_exercise_id) DO UPDATE SET substitute_exercise_id=excluded.substitute_exercise_id",
        (session_id, original_id, substitute_id),
    )


def create_goal(database: sqlite3.Connection, title: str, goal_type: str, target_value: float, units: str | None, exercise_id: int | None, starts_at: str, target_at: str | None) -> sqlite3.Row:
    if not title.strip() or target_value < 0:
        raise ValueError("Goal title and target are required")
    cursor = database.execute(
        "INSERT INTO goal_entries(title,goal_type,target_value,units,exercise_id,starts_at,target_at) VALUES(?,?,?,?,?,?,?)",
        (title.strip(), goal_type, target_value, units, exercise_id, starts_at, target_at),
    )
    return database.execute("SELECT * FROM goal_entries WHERE id=?", (cursor.lastrowid,)).fetchone()


def update_session_totals(database: sqlite3.Connection, session_id: int) -> sqlite3.Row:
    row = database.execute(
        "SELECT COUNT(*) AS set_count,SUM(CASE WHEN set_kind='work' THEN 1 ELSE 0 END) AS work_set_count,"
        "COALESCE(SUM(reps),0) AS total_reps,"
        "COALESCE(SUM(CASE WHEN load IS NOT NULL THEN reps*load ELSE 0 END),0) AS total_volume "
        "FROM performed_sets WHERE session_id=? AND deleted_at IS NULL",
        (session_id,),
    ).fetchone()
    database.execute(
        "INSERT INTO session_totals(session_id,set_count,work_set_count,total_reps,total_volume,updated_at) "
        "VALUES(?,?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET set_count=excluded.set_count,"
        "work_set_count=excluded.work_set_count,total_reps=excluded.total_reps,total_volume=excluded.total_volume,updated_at=excluded.updated_at",
        (session_id, row["set_count"], row["work_set_count"] or 0, row["total_reps"], row["total_volume"], utc_now()),
    )
    return database.execute("SELECT * FROM session_totals WHERE session_id=?", (session_id,)).fetchone()


def completed_sessions(database: sqlite3.Connection) -> list[sqlite3.Row]:
    return database.execute(
        "SELECT s.*,t.set_count,t.work_set_count,t.total_reps,t.total_volume,t.duration_seconds "
        "FROM sessions s LEFT JOIN session_totals t ON t.session_id=s.id "
        "WHERE s.status='completed' ORDER BY s.completed_at DESC"
    ).fetchall()


def rename_split(database: sqlite3.Connection, split_id: int, name: str) -> None:
    if not name.strip():
        raise ValueError("Split name is required")
    database.execute("UPDATE split_templates SET name=? WHERE id=?", (name.strip(), split_id))


def rename_split_day(database: sqlite3.Connection, split_day_id: int, name: str) -> None:
    if not name.strip():
        raise ValueError("Workout day name is required")
    database.execute("UPDATE split_days SET day_name=? WHERE id=?", (name.strip(), split_day_id))


def move_split_day(database: sqlite3.Connection, split_day_id: int, direction: int) -> None:
    row = database.execute("SELECT split_id,day_order FROM split_days WHERE id=?", (split_day_id,)).fetchone()
    if not row:
        raise ValueError("Workout day does not exist")
    target_order = row["day_order"] + direction
    target = database.execute("SELECT id FROM split_days WHERE split_id=? AND day_order=?", (row["split_id"], target_order)).fetchone()
    if target and row["day_order"] > 0 and target_order > 0:
        temporary = database.execute("SELECT MAX(day_order) FROM split_days WHERE split_id=?", (row["split_id"],)).fetchone()[0] + 1
        database.execute("UPDATE split_days SET day_order=? WHERE id=?", (temporary, split_day_id))
        database.execute("UPDATE split_days SET day_order=? WHERE id=?", (row["day_order"], target["id"]))
        database.execute("UPDATE split_days SET day_order=? WHERE id=?", (target_order, split_day_id))


def reorder_split_days(database: sqlite3.Connection, split_id: int, ordered_ids: list[int]) -> None:
    current_ids = [row['id'] for row in database.execute(
        'SELECT id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order', (split_id,)
    ).fetchall()]
    if (not current_ids or len(ordered_ids) != len(current_ids)
            or len(set(ordered_ids)) != len(ordered_ids) or set(ordered_ids) != set(current_ids)):
        raise ValueError('The submitted order must include every workout day exactly once')
    highest = database.execute('SELECT MAX(day_order) FROM split_days WHERE split_id=?', (split_id,)).fetchone()[0]
    for index, day_id in enumerate(ordered_ids, start=1):
        database.execute('UPDATE split_days SET day_order=? WHERE id=?', (highest + index, day_id))
    for index, day_id in enumerate(ordered_ids, start=1):
        database.execute('UPDATE split_days SET day_order=? WHERE id=?', (index, day_id))


def delete_split_day(database: sqlite3.Connection, split_day_id: int) -> None:
    row = database.execute("SELECT split_id,day_order FROM split_days WHERE id=?", (split_day_id,)).fetchone()
    if not row:
        raise ValueError("Workout day does not exist")
    database.execute("DELETE FROM split_days WHERE id=?", (split_day_id,))
    remaining = database.execute("SELECT id FROM split_days WHERE split_id=? AND day_order>0 ORDER BY day_order", (row["split_id"],)).fetchall()
    for order, item in enumerate(remaining, start=1):
        database.execute("UPDATE split_days SET day_order=? WHERE id=?", (order, item["id"]))


def edit_template_exercise(database: sqlite3.Connection, template_exercise_id: int, target_sets: int | None, target_reps_min: int | None, target_reps_max: int | None, approve_fixed_change: bool = False) -> None:
    if any(v is not None and v<1 for v in (target_sets,target_reps_min,target_reps_max)) or ((target_reps_min is None)!=(target_reps_max is None)) or (target_reps_min is not None and target_reps_max<target_reps_min):
        raise ValueError("Invalid template targets")
    row=database.execute('SELECT fixed_sets FROM template_exercises WHERE id=?',(template_exercise_id,)).fetchone()
    if row and row['fixed_sets'] is not None and target_sets != row['fixed_sets']:
        if not approve_fixed_change or target_sets is None:
            raise ValueError('Changing this fixed set count requires explicit approval and a set count')
        database.execute('UPDATE template_exercises SET fixed_sets=? WHERE id=?',(target_sets,template_exercise_id))
    database.execute(
        "UPDATE template_exercises SET target_sets=?,target_reps_min=?,target_reps_max=? WHERE id=?",
        (target_sets, target_reps_min, target_reps_max, template_exercise_id),
    )


def delete_template_exercise(database: sqlite3.Connection, template_exercise_id: int) -> None:
    database.execute("DELETE FROM template_exercises WHERE id=?", (template_exercise_id,))
