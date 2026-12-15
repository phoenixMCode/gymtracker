"""Never allow HTTP tests to write to the user's workout database."""
from dataclasses import replace
import pytest
import app.main as main
from app.database import connect, migrate
from app.schema import MIGRATIONS


@pytest.fixture(autouse=True)
def isolated_application_data(tmp_path, monkeypatch):
    database = tmp_path / 'test.sqlite3'
    media = tmp_path / 'media'
    media.mkdir()
    monkeypatch.setattr(main,'settings',replace(main.settings,database_path=database,media_path=media,database_url="",cloud_mode=False))
    with connect(database) as db:
        migrate(db,MIGRATIONS)
