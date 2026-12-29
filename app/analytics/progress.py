import sqlite3

from app.analytics.workouts import load_in


def exercise_history(database: sqlite3.Connection, rows=None) -> list[dict]:
    exercises = database.execute(
        "SELECT id, display_name, units FROM exercises ORDER BY display_name"
    ).fetchall()
    if rows is None:
        set_rows = database.execute(
            "SELECT ps.id, ps.exercise_id, ps.reps, ps.load, ps.units, ps.completed_at, ps.session_id "
            "FROM performed_sets ps WHERE ps.deleted_at IS NULL "
            "AND ps.set_kind='work' ORDER BY ps.completed_at"
        ).fetchall()
    else:
        columns = ("id", "exercise_id", "reps", "load", "units", "completed_at", "session_id")
        set_rows = [
            {key: row[key] for key in columns}
            for row in rows
            if row["deleted_at"] is None and row["set_kind"] == "work"
        ]
    rows_by_exercise = {}
    for row in set_rows:
        rows_by_exercise.setdefault(row["exercise_id"], []).append(row)
    results = []
    for exercise in exercises:
        rows = rows_by_exercise.get(exercise["id"], [])
        if not rows:
            continue
        rows = [{**dict(row), 'load': load_in(row['load'], row['units'], exercise['units']),
                 'units': exercise['units']} for row in rows]
        max_reps = max(rows, key=lambda row: row["reps"])
        max_loads = [row for row in rows if row["load"] is not None]
        heaviest = max(max_loads, key=lambda row: row["load"]) if max_loads else None
        estimates = []
        for row in rows:
            if row["load"] is not None and 1 < row["reps"] <= 10:
                estimate = row["load"] * (1 + row["reps"] / 30)
                estimates.append({"set_id": row["id"], "value": round(estimate, 1), "units": row["units"], "reps": row["reps"], "load": row["load"]})
        estimate = max(estimates, key=lambda item: item["value"]) if estimates else None
        singles = [row for row in rows if row["reps"] == 1 and row["load"] is not None]
        actual_single = max(singles, key=lambda row: row["load"]) if singles else None
        results.append({
            "exercise": exercise,
            "rep_pr": max_reps,
            "heaviest": heaviest,
            "estimate": estimate,
            "actual_single": actual_single,
            "samples": len(rows),
        })
    return results


def overview_summary(database: sqlite3.Connection, rows=None) -> dict:
    history = exercise_history(database, rows=rows)
    if rows is None:
        recent_win = database.execute(
            "SELECT ps.id,ps.exercise_id,ps.reps,ps.load,ps.units,ps.completed_at,e.display_name "
            "FROM performed_sets ps JOIN exercises e ON e.id=ps.exercise_id "
            "WHERE ps.deleted_at IS NULL AND ps.set_kind='work' AND ps.load IS NOT NULL "
            "ORDER BY ps.completed_at DESC LIMIT 1"
        ).fetchone()
        chart_rows = database.execute(
            "SELECT ps.exercise_id,ps.completed_at,ps.load,ps.reps,ps.units,e.display_name "
            "FROM performed_sets ps JOIN exercises e ON e.id=ps.exercise_id "
            "WHERE ps.deleted_at IS NULL AND ps.set_kind='work' "
            "AND ps.load IS NOT NULL ORDER BY ps.completed_at"
        ).fetchall()
    else:
        candidates = [
            row for row in rows
            if row["deleted_at"] is None and row["set_kind"] == "work" and row["load"] is not None
        ]
        latest = max(candidates, key=lambda row: (row["completed_at"], row["id"]), default=None)
        recent_win = {
            key: latest[key]
            for key in ("id", "exercise_id", "reps", "load", "units", "completed_at", "display_name")
        } if latest else None
        chart_rows = candidates
    estimated_1rm = max(
        (item["estimate"] for item in history if item["estimate"] is not None),
        key=lambda estimate: estimate["value"],
        default=None,
    )
    splits = database.execute(
        "SELECT s.id,s.name,s.is_active,d.day_name,d.day_order "
        "FROM split_templates s LEFT JOIN split_days d ON d.split_id=s.id AND d.day_order>0 "
        "WHERE s.is_active=1 ORDER BY d.day_order"
    ).fetchall()
    body_weight = database.execute(
        "SELECT weight,units,measured_at FROM body_weight_entries ORDER BY measured_at DESC LIMIT 30"
    ).fetchall()
    series = []
    rows_by_exercise = {}
    names = {}
    for row in chart_rows:
        rows_by_exercise.setdefault(row["exercise_id"], []).append(row)
        names[row["exercise_id"]] = row["display_name"]
    for exercise_id, exercise_rows in rows_by_exercise.items():
        chart = []
        for row in exercise_rows:
            if 1 < row["reps"] <= 10:
                chart.append({"date": row["completed_at"][:10], "estimate": round(row["load"] * (1 + row["reps"] / 30), 1)})
        if chart:
            series.append({"name": names[exercise_id], "points": chart})
    return {"recent_win": recent_win, "estimated_1rm": estimated_1rm, "splits": splits, "body_weight": body_weight, "exercise_series": series}
