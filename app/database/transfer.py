"""Preview a read-only SQLite snapshot; --apply copies it into an empty cloud DB.

Never overwrites cloud records, changes the source, or copies videos/local paths.
Run before the first successful cloud startup, with both dashboards stopped.
"""
import argparse
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.database.connection import connect, migrate, transaction
from app.database.postgres import ID_TABLES
from app.database.schema import MIGRATIONS

EXCLUDED = {'schema_migrations', 'videos', 'pc_worker', 'coaching_jobs'}


@contextmanager
def source_snapshot(path):
    path = Path(path).resolve(strict=True)
    source = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    snapshot = sqlite3.connect(':memory:', isolation_level=None)
    snapshot.row_factory = sqlite3.Row
    try:
        source.backup(snapshot)
        snapshot.execute('PRAGMA foreign_keys=ON')
        migrate(snapshot, MIGRATIONS)
        if snapshot.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('Source has foreign-key errors; resolve them before transfer')
        yield snapshot
    finally:
        source.close()
        snapshot.close()


def transfer_tables(source):
    # Only names from our known schema are eligible, never arbitrary source tables.
    with connect(':memory:') as expected:
        migrate(expected, MIGRATIONS)
        pending = {row[0] for row in expected.execute("SELECT name FROM sqlite_master WHERE type='table'")} - EXCLUDED
    ordered = []
    while pending:
        ready = sorted(table for table in pending if not {
            row['table'] for row in source.execute(f'PRAGMA foreign_key_list("{table}")')
        } & pending)
        if not ready:
            raise ValueError('Unsupported cyclic foreign keys')
        ordered.extend(ready)
        pending.difference_update(ready)
    return ordered


def copy_snapshot(source, target):
    if getattr(target, 'dialect', None) != 'postgres':
        raise ValueError('The destination must be PostgreSQL')
    tables = transfer_tables(source)
    migrate(target, MIGRATIONS)
    counts = {}
    with transaction(target):
        for table in tables + ['videos', 'pc_worker', 'coaching_jobs']:
            if target.execute(f'SELECT 1 FROM "{table}" LIMIT 1').fetchone():
                raise ValueError('Cloud database is not empty; nothing was copied. Never clear existing records automatically.')
        for table in tables:
            rows = source.execute(f'SELECT * FROM "{table}"').fetchall()
            counts[table] = len(rows)
            if not rows:
                continue
            columns = ','.join('"' + name + '"' for name in rows[0].keys())
            placeholders = ','.join('?' for _ in rows[0].keys())
            for row in rows:
                target.execute(f'INSERT INTO "{table}" ({columns}) VALUES ({placeholders})', tuple(row))
        for table in sorted(ID_TABLES):
            # IDs are preserved; the next insert must start after imported IDs.
            target.execute(f"SELECT setval(pg_get_serial_sequence('gymtracker.{table}','id'), COALESCE(MAX(id),1), MAX(id) IS NOT NULL) FROM {table}")
        for table, count in counts.items():
            if target.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] != count:
                raise ValueError('Row verification failed; transfer rolled back')
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    with source_snapshot(args.source) as source:
        if args.apply:
            url = os.environ.get('DATABASE_URL', '')
            if not url.startswith(('postgresql://', 'postgres://')):
                raise SystemExit('Set DATABASE_URL privately before applying the transfer')
            with connect(url) as target:
                counts = copy_snapshot(source, target)
        else:
            counts = {table: source.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                      for table in transfer_tables(source)}
        print(json.dumps({'applied': args.apply, 'rows': counts, 'videos_copied': False}, indent=2))


if __name__ == '__main__':
    main()
