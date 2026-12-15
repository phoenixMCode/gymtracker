import csv
import hashlib
import io
import json
import sqlite3


def preview_csv(content: bytes) -> dict:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    return {"columns": reader.fieldnames or [], "row_count": len(rows), "rows": rows[:10]}


def stable_source_key(source: str, batch_id: str) -> str:
    return hashlib.sha256(f"{batch_id}\0{source}".encode("utf-8")).hexdigest()


def import_csv(database: sqlite3.Connection, content: bytes, batch_id: str) -> dict:
    preview = preview_csv(content)
    text = content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    imported = 0
    duplicates = 0
    exceptions = []
    for index, row in enumerate(rows, start=2):
        source_key = stable_source_key(json.dumps(row, sort_keys=True), batch_id)
        existing = database.execute(
            "SELECT 1 FROM imports WHERE source_record_key=?", (source_key,)
        ).fetchone()
        if existing:
            duplicates += 1
            continue
        try:
            display_name = (row.get("exercise") or row.get("Exercise") or "").strip()
            if not display_name:
                exceptions.append({"row": index, "reason": "Missing exercise name"})
                continue
            exercise = database.execute(
                "SELECT id FROM exercises WHERE display_name=?", (display_name,)
            ).fetchone()
            if not exercise:
                units = row.get("units") or row.get("Units") or "kg"
                database.execute(
                    "INSERT INTO exercises(stable_id,display_name,units) VALUES(?,?,?)",
                    (stable_source_key(display_name, "exercise"), display_name, units),
                )
            database.execute(
                "INSERT INTO imports(source_record_key,batch_id,record_type,original_json,normalized_json) VALUES(?,?,?,?,?)",
                (source_key, batch_id, "csv_row", json.dumps(row), json.dumps({"exercise": display_name})),
            )
            imported += 1
        except sqlite3.Error as error:
            exceptions.append({"row": index, "reason": str(error)})
    return {"imported": imported, "duplicates": duplicates, "exceptions": exceptions, **preview}
