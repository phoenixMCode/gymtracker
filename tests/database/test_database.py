import sqlite3
import unittest

from app.database.connection import connect, migrate, transaction


class DatabaseTests(unittest.TestCase):
    def test_foreign_keys_and_close(self):
        with connect(":memory:") as db:
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            migrate(db, {1: (
                "CREATE TABLE parent (id INTEGER PRIMARY KEY)",
                "CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))",
            )})
            with self.assertRaises(sqlite3.IntegrityError), transaction(db):
                db.execute("INSERT INTO child VALUES (99)")
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")

    def test_commit_and_rollback(self):
        with connect(":memory:") as db:
            db.execute("CREATE TABLE example (value INTEGER UNIQUE)")
            with transaction(db):
                db.execute("INSERT INTO example VALUES (1)")
            with self.assertRaises(sqlite3.IntegrityError), transaction(db):
                db.execute("INSERT INTO example VALUES (2)")
                db.execute("INSERT INTO example VALUES (1)")
            self.assertEqual([r[0] for r in db.execute("SELECT value FROM example")], [1])

    def test_migrations_are_retry_safe_and_incremental(self):
        with connect(":memory:") as db:
            versions = {1: ("CREATE TABLE example (value INTEGER)",)}
            migrate(db, versions)
            migrate(db, versions)
            versions[2] = ("ALTER TABLE example ADD COLUMN note TEXT",)
            migrate(db, versions)
            rows = db.execute("SELECT version, applied_at FROM schema_migrations").fetchall()
            self.assertEqual([r[0] for r in rows], [1, 2])
            self.assertTrue(all(r[1].endswith("Z") for r in rows))
            db.execute("INSERT INTO example VALUES (1, 'ready')")

    def test_failed_upgrade_rolls_back_schema_and_history(self):
        with connect(":memory:") as db:
            versions = {1: ("CREATE TABLE example (value INTEGER)",)}
            migrate(db, versions)
            versions[2] = ("ALTER TABLE example ADD COLUMN note TEXT", "INVALID SQL")
            with self.assertRaises(sqlite3.OperationalError):
                migrate(db, versions)
            self.assertEqual(len(db.execute("PRAGMA table_info(example)").fetchall()), 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0], 1)
            versions[2] = ("ALTER TABLE example ADD COLUMN note TEXT",)
            migrate(db, versions)

    def test_rejects_gaps_newer_database_and_nested_transactions(self):
        with connect(":memory:") as db:
            with self.assertRaises(ValueError):
                migrate(db, {2: ("SELECT 1",)})
            migrate(db, {1: ("SELECT 1",)})
            with self.assertRaises(ValueError):
                migrate(db, {})
            with transaction(db):
                with self.assertRaises(ValueError), transaction(db):
                    pass
                self.assertTrue(db.in_transaction)
