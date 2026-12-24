"""Preferences live inside the authenticated account's private database schema."""
from app.database.connection import connect, transaction


def load(target):
    with connect(target) as database:
        row = database.execute('SELECT diagram_model,display_units FROM account_preferences WHERE singleton=1').fetchone()
        return dict(row) if row else None


def save(target, diagram_model, display_units):
    with connect(target) as database, transaction(database):
        save_in_transaction(database, diagram_model, display_units)


def save_in_transaction(database, diagram_model, display_units):
    if diagram_model not in {'male', 'female'} or display_units not in {'lb', 'kg'}:
        raise ValueError('Choose a diagram style and pounds or kilograms')
    database.execute('INSERT INTO account_preferences(singleton,diagram_model,display_units) VALUES(1,?,?) '
                     'ON CONFLICT(singleton) DO UPDATE SET diagram_model=excluded.diagram_model,display_units=excluded.display_units',
                     (diagram_model, display_units))
