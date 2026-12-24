"""SQLite primitives. Call migrate at startup before serving requests.

Each migration is an ordered tuple of individual SQL statements (not scripts).
Use one connection per request; connections are closed by connect's context.
"""

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def connect(path: str | Path) -> Iterator[sqlite3.Connection]:
    """Open an existing database location with foreign keys and explicit writes."""
    if str(path).startswith(("postgresql://", "postgres://")):
        from app.database.postgres import PostgresConnection
        connection = PostgresConnection(str(path))
        try:
            yield connection
        finally:
            connection.close()
        return
    connection = sqlite3.connect(str(path), isolation_level=None, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
    finally:
        connection.close()


@contextmanager
def transaction(connection: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Commit all writes together; rollback on failure. Nesting is rejected."""
    if connection.in_transaction:
        raise ValueError("Nested transactions are not supported")
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def migrate(
    connection: sqlite3.Connection,
    migrations: Mapping[int, Sequence[str]],
) -> None:
    """Apply contiguous versions starting at 1 atomically and retry safely.

    Statements must not contain transaction control or executescript calls.
    Applied migrations are immutable: add a new version for schema changes.
    The caller supplies the domain schema; this module invents none.
    """
    versions = sorted(migrations)
    if versions != list(range(1, len(versions) + 1)):
        raise ValueError("Migration versions must be contiguous starting at 1")
    with transaction(connection):
        if getattr(connection, "dialect", None) == "postgres":
            connection.prepare_schema()
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version INTEGER PRIMARY KEY, "
            "applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')))"
        )
        applied = [row[0] for row in connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        )]
        if applied != versions[:len(applied)]:
            raise ValueError("Database migration history is incompatible with this application")
        for version in versions[len(applied):]:
            for statement in migrations[version]:
                connection.execute(statement)
            connection.execute(
                "INSERT INTO schema_migrations (version) VALUES (?)", (version,)
            )
