"""Local, repeatable import of the inspected Notion staging JSON inside a ZIP.

Run: py -m app.integrations.notion_import ZIP --database PATH [--apply] [--unit lb|kg]
Unspecified units remain unknown. No source SQL, markup or instructions execute.
"""
import argparse
import hashlib
import json
import re
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from app.database.connection import connect, migrate, transaction
from app.programs.muscles import set_muscles
from app.database.schema import MIGRATIONS


def uid(value):
    return str(uuid5(NAMESPACE_URL, value))


def page_id(value):
    match = re.search(r'([0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?:[?/#]|$)', value or '')
    return str(UUID(match[1])) if match else value


def tags(value):
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(value or '[]')
        return parsed if isinstance(parsed, list) else []
    except (ValueError, TypeError):
        return []


def number(value, integer=False):
    value = str(value if value is not None else '').strip()
    if not re.fullmatch(r'\d+' if integer else r'\d+(?:\.\d+)?', value):
        return None
    return int(value) if integer else float(value)


def import_zip(path, database, *, apply=False, unit='unknown'):
    if unit not in ('lb','kg','unknown'):
        raise ValueError('Unsupported unit')
    path, database = Path(path), Path(database)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo('notion_workout_export.json')
        if info.file_size > 50_000_000:
            raise ValueError('Export JSON exceeds 50 MB')
        data = json.loads(archive.read(info))
    report = {'sources': len(data['sources']), 'pages': len(data['pages']),
              'rows': sum(len(s.get('rows') or []) for s in data['sources']),
              'exercises': 0, 'sets': 0, 'already_present': 0, 'issues': []}
    if apply:
        database.parent.mkdir(parents=True, exist_ok=True)
        archive_dir = database.parent / 'import_archive'
        archive_dir.mkdir(exist_ok=True)
        destination = archive_dir / f'{digest}.zip'
        if not destination.exists():
            shutil.copyfile(path, destination)
    # Preview always uses an isolated database; it never modifies the live database.
    with connect(database if apply else ':memory:') as db:
        migrate(db, MIGRATIONS)
        with transaction(db):
            db.execute('INSERT OR IGNORE INTO notion_batches VALUES (?,?,?,?)',
                       (digest, path.name, datetime.now(UTC).isoformat(), json.dumps(data.get('extraction_notes', {}))))
            pages = {p['id']: p for p in data['pages']}
            for p in data['pages']:
                db.execute('INSERT OR IGNORE INTO notion_pages VALUES (?,?,?)', (p['id'], p.get('title',''), json.dumps(p)))
            exercise_map = {}
            for source in data['sources']:
                db.execute('INSERT OR IGNORE INTO notion_sources VALUES (?,?,?)',
                           (source['id'], source.get('title',''), json.dumps({k:v for k,v in source.items() if k != 'rows'})))
                if source.get('title') != 'All Exercises':
                    continue
                for row in source.get('rows') or []:
                    pid = page_id(row.get('url'))
                    if not pid or not row.get('Name'):
                        continue
                    mapped = db.execute('SELECT exercise_id FROM exercise_source_pages WHERE source_page=?',(pid,)).fetchone()
                    if mapped:
                        exercise_map[pid] = mapped[0]
                        continue
                    label = ' / '.join(pages.get(p,{}).get('title',p) for p in source.get('parents',[]))
                    cursor = db.execute('INSERT OR IGNORE INTO exercises (stable_id,display_name,source_page,source_label,units,tracking_mode) VALUES (?,?,?,?,?,?)',
                               (uid('notion-exercise:'+pid),row['Name'],pid,label,unit,'unknown'))
                    eid = db.execute('SELECT id FROM exercises WHERE source_page=?',(pid,)).fetchone()[0]
                    exercise_map[pid] = eid
                    db.execute('INSERT OR IGNORE INTO exercise_source_pages VALUES (?,?,?)',(pid,eid,label))
                    report['exercises'] += cursor.rowcount
                    if cursor.rowcount:
                        set_muscles(db,eid,tags(row.get('Muscle Group')),tags(row.get('Focus')))
                        db.execute('INSERT OR IGNORE INTO exercise_aliases(exercise_id,historical_name,source_key) VALUES (?,?,?)',(eid,row['Name'],pid))
            fingerprints = {}
            for source in data['sources']:
                parents = [exercise_map[p] for p in source.get('parents',[]) if p in exercise_map]
                for index, row in enumerate(source.get('rows') or []):
                    key = source['id'] + ':' + (page_id(row.get('url')) or uid(json.dumps(row,sort_keys=True)))
                    existing = db.execute('SELECT raw_json FROM notion_records WHERE source_key=?',(key,)).fetchone()
                    if existing:
                        report['already_present'] += 1
                        if json.loads(existing[0]) != row:
                            report['issues'].append({'source_key':key,'reasons':['Source changed; original import retained']})
                        continue
                    reasons = []
                    normalized = {}
                    history = None
                    if 'Reps' in row and len(parents) == 1:
                        exercise = db.execute('SELECT * FROM exercises WHERE id=?',(parents[0],)).fetchone()
                        raw_date = row.get('Date') or row.get('Date Created')
                        try:
                            date = datetime.fromisoformat(raw_date.replace('Z','+00:00'))
                            if date.tzinfo is None:
                                raise ValueError('No timezone')
                            timestamp = date.astimezone(UTC).isoformat()
                        except (ValueError, AttributeError, TypeError):
                            timestamp = None
                            reasons.append('Missing or ambiguous date')
                        reps, load = number(row.get('Reps'), True), number(row.get('Weight'))
                        if reps is None or reps <= 0:
                            reps = None
                            reasons.append('Reps require review; original retained')
                        if load is None:
                            reasons.append('Load requires review; original retained')
                        if unit == 'unknown':
                            reasons.append('Unit not confirmed')

                        fingerprint = (exercise['display_name'].casefold(), raw_date, str(row.get('Reps')),str(row.get('Weight')))
                        if fingerprint in fingerprints:
                            reasons.append('Possible copied history: ' + fingerprints[fingerprint])
                        else:
                            fingerprints[fingerprint] = key
                        normalized = {'exercise_id':parents[0], 'reps':reps, 'load':load, 'unit':unit, 'recorded_at':timestamp}
                        history = (key,parents[0],timestamp,reps,load,unit,str(row.get('Reps','')),str(row.get('Weight','')),'; '.join(reasons))
                    elif source.get('title') != 'All Exercises':
                        reasons.append('Preserved as source record; requires mapping or review')
                    db.execute('INSERT INTO notion_records VALUES (?,?,?,?,?,?)',
                               (key,digest,source['id'],json.dumps(row),json.dumps(normalized),'; '.join(reasons)))
                    if history:
                        db.execute('INSERT INTO notion_history VALUES (?,?,?,?,?,?,?,?,?)',history)
                        report['sets'] += 1
                    if reasons:
                        report['issues'].append({'source_key':key,'reasons':reasons})
        report['stored_review_rows'] = db.execute("SELECT COUNT(*) FROM notion_records WHERE review_reason<>''").fetchone()[0]
    report['extraction_notes'] = data.get('extraction_notes',{})
    if apply:
        report_path = database.parent / 'import_report.json'
        if report['already_present'] == 0 or not report_path.exists():
            report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip')
    parser.add_argument('--database',default='data/gymserver.sqlite3')
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--unit',choices=['lb','kg','unknown'],default='unknown')
    args = parser.parse_args()
    result = import_zip(args.zip,args.database,apply=args.apply,unit=args.unit)
    print(json.dumps({k:v for k,v in result.items() if k not in ('issues','extraction_notes')},indent=2))
    print('Rows needing review:',len(result['issues']))
