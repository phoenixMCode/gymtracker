"""Integration tests run only against an explicitly supplied disposable local DB."""
import os
from dataclasses import replace
from urllib.parse import urlparse

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import main
from app.integrations import pc_jobs
from app.programs.baseline import install_baseline
from app.database.transfer import copy_snapshot, source_snapshot
from app.database.connection import connect, migrate, transaction
from app.programs.muscles import set_muscles
from app.database.postgres import connection_pool, translate
from app.database.schema import MIGRATIONS
from app.workouts.training import (
    complete_session,
    get_or_create_session,
    log_set,
    update_session_totals,
)


def test_pool_reuses_connection_and_rolls_back(postgres_url):
    with connection_pool(postgres_url):
        with connect(postgres_url) as db:
            migrate(db, MIGRATIONS)
            backend = db.execute('SELECT pg_backend_pid()').fetchone()[0]
            db.execute('BEGIN')
            db.execute("INSERT INTO exercises(stable_id,display_name) VALUES ('rollback-check','Temporary')")
        with connect(postgres_url) as db:
            assert db.execute('SELECT pg_backend_pid()').fetchone()[0] == backend
            assert db.execute("SELECT count(*) FROM exercises WHERE stable_id='rollback-check'").fetchone()[0] == 0


def test_sql_translation_preserves_literals():
    assert translate("SELECT '?' AS literal WHERE id=?") == "SELECT '?' AS literal WHERE id=%s"


@pytest.fixture
def postgres_url():
    url = os.getenv('TEST_POSTGRES_URL')
    if not url:
        pytest.skip('Set TEST_POSTGRES_URL to a disposable local PostgreSQL database')
    assert urlparse(url).hostname in {'127.0.0.1', 'localhost'}, 'Never reset a remote database'
    with psycopg.connect(url, autocommit=True) as db:
        db.execute('DROP SCHEMA IF EXISTS gymtracker CASCADE')
    yield url


def test_postgres_migrations_workouts_and_pages(postgres_url, monkeypatch):
    with connect(postgres_url) as db:
        migrate(db, MIGRATIONS)
        migrate(db, MIGRATIONS)
        with transaction(db):
            install_baseline(db)
        day = db.execute('SELECT id FROM split_days ORDER BY id LIMIT 1').fetchone()[0]
        exercise = db.execute('SELECT id FROM exercises ORDER BY id LIMIT 1').fetchone()[0]
        with transaction(db):
            session = get_or_create_session(db, day)
            performed, created = log_set(db, session['id'], exercise, 5, 100, 'lb', 'pg-once')
            assert created
            repeated, created = log_set(db, session['id'], exercise, 5, 100, 'lb', 'pg-once')
            assert not created and repeated['id'] == performed['id']
            set_muscles(db, exercise, ['Chest', 'chest'], [])
        with pytest.raises(psycopg.errors.ForeignKeyViolation), transaction(db):
            db.execute('INSERT INTO session_exercises(session_id,exercise_id) VALUES (?,?)', (-1, exercise))
        with transaction(db):
            complete_session(db, session['id'])
            assert update_session_totals(db, session['id'])['work_set_count'] == 1
        assert db.execute("SELECT COUNT(*) FROM muscle_groups WHERE lower(name)='chest' AND kind='group'").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM pg_tables WHERE schemaname='gymtracker' AND NOT rowsecurity AND tablename<>'schema_migrations'").fetchone()[0] == 0
        pc_jobs.poll(db, True)
        job_id = pc_jobs.enqueue(db, 'chat', {}, 'How should I train?')
        job = pc_jobs.poll(db, True)
        pc_jobs.finish(db, job_id, job['lease'], 'Keep your effort steady.')
        assert not pc_jobs.status(db)['pending']
    monkeypatch.setattr(main, 'settings', replace(main.settings, database_url=postgres_url))
    with TestClient(main.app) as client:
        for path in ['/', '/overview', '/program', '/history', '/progress', '/coaching', '/coaching/chat', '/videos', '/export/workout-history']:
            response = client.get(path)
            assert response.status_code == 200, (path, response.text[:200])
        response = client.get(f'/?split_day_id={day}')
        assert response.status_code == 200


def test_transfer_preserves_ids_excludes_videos_and_refuses_overwrite(postgres_url, tmp_path):
    source_path = tmp_path / 'source.sqlite3'
    with connect(source_path) as source:
        migrate(source, MIGRATIONS)
        with transaction(source):
            install_baseline(source)
            source.execute("INSERT INTO exercises(id,stable_id,display_name) VALUES(500,'high-id','High ID')")
            source.execute("INSERT INTO videos(stable_id,local_path) VALUES('video','private-pc-path.mp4')")
    original = source_path.read_bytes()
    with source_snapshot(source_path) as source, connect(postgres_url) as target:
        counts = copy_snapshot(source, target)
        assert counts['exercises'] > 0
        assert target.execute('SELECT COUNT(*) FROM videos').fetchone()[0] == 0
        assert target.execute("SELECT display_name FROM exercises WHERE id=500").fetchone()[0] == 'High ID'
        inserted = target.execute("INSERT INTO exercises(stable_id,display_name) VALUES('next','Next')")
        assert inserted.lastrowid > 500
        with pytest.raises(ValueError, match='not empty'):
            copy_snapshot(source, target)
        assert target.execute('SELECT COUNT(*) FROM exercises').fetchone()[0] == counts['exercises'] + 1
    assert source_path.read_bytes() == original
