"""Never allow HTTP tests to write to the user's workout database."""
from dataclasses import replace

import pytest

from app import main
from app.database.connection import connect, migrate
from app.database.schema import MIGRATIONS


@pytest.fixture(autouse=True)
def isolated_application_data(tmp_path, monkeypatch):
    database = tmp_path / 'test.sqlite3'
    media = tmp_path / 'media'
    media.mkdir()
    monkeypatch.setattr(main,'settings',replace(main.settings,database_path=database,media_path=media,database_url="",cloud_mode=False))
    with connect(database) as db:
        migrate(db,MIGRATIONS)
        # Most workflow tests represent an established account. Onboarding tests
        # explicitly remove this record to exercise a newly created tracker.
        db.execute("INSERT INTO account_preferences(singleton,diagram_model,display_units) VALUES(1,'male','lb')")
