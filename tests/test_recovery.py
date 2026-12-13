"""Real v0.10 schema with synthetic data in disposable copies only."""
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]

from business import Business
from gateway import GatewayBusiness, init_db
from personalized import ActionBusiness
from service import Service
from preview_fixtures import copy_empty_seed
from review import Review
from tools.db_snapshot import snapshot, validate


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def make_database(self, name="source.sqlite", *, wal=False):
        path = self.root / name
        copy_empty_seed(path)
        init_db(path)
        if wal:
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        return path

    @staticmethod
    def create_item(business, title, op_id="op-create", revision=0):
        return business.command("createItem", {"title": title}, op_id, revision)

    def assert_init_rejected(self, path, error_type, message, start=init_db):
        opened = []
        real_connect = sqlite3.connect

        def capture(*args, **kwargs):
            connection = real_connect(*args, **kwargs)
            opened.append(connection)
            self.addCleanup(connection.close)
            return connection

        with patch("sqlite3.connect", side_effect=capture), self.assertRaisesRegex(error_type, message):
            start(path)
        self.assertTrue(opened)
        for connection in opened:
            with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed"):
                connection.execute("SELECT 1")

    def test_wal_online_backup_is_committed_snapshot_and_restores_receipt(self):
        source_path = self.make_database(wal=True)
        source = GatewayBusiness(source_path)
        self.addCleanup(source.c.close)
        saved = self.create_item(source, "已提交的虚构事项")
        self.assertEqual(saved["revision"], 1)

        # A second, real writer is paused after writing an item but before its receipt.
        backup_path = self.root / "restored.sqlite"
        writer = GatewayBusiness(source_path)
        self.addCleanup(writer.c.close)

        def take_snapshot():
            snapshot(source_path, backup_path)

        writer.c.create_function("snapshot_now", 0, take_snapshot)
        writer.c.execute("""
            CREATE TEMP TRIGGER pause_before_receipt BEFORE INSERT ON command_receipts
            BEGIN SELECT snapshot_now(); END
        """)
        self.create_item(writer, "快照之后才提交的虚构事项", "op-later", 1)
        self.assertEqual(source.rev(), 2)
        self.assertEqual(len(source.query("item")["records"]), 2)

        restored_path = self.root / "fresh.sqlite"
        snapshot(backup_path, restored_path)
        restored = GatewayBusiness(restored_path)
        self.addCleanup(restored.c.close)
        items = restored.query("item")
        self.assertEqual(items["revision"], 1)
        self.assertEqual([row["title"] for row in items["records"]], ["已提交的虚构事项"])
        self.assertEqual(
            restored.query("item", id=saved["itemId"])["records"][0]["title"],
            "已提交的虚构事项",
        )

        # The receipt travelled with the backup, so a lost-response retry stays idempotent.
        retry = self.create_item(restored, "已提交的虚构事项")
        self.assertTrue(retry["duplicate"])
        self.assertEqual(retry["revision"], 1)
        self.assertEqual(len(restored.query("item")["records"]), 1)
        with closing(sqlite3.connect(backup_path)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_business_write_rolls_back_on_receipt_failure(self):
        path = self.make_database()
        business = GatewayBusiness(path)
        self.addCleanup(business.c.close)
        business.c.execute("""
            CREATE TRIGGER fail_receipt BEFORE INSERT ON command_receipts
            BEGIN SELECT RAISE(ABORT, 'synthetic receipt failure'); END
        """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "synthetic receipt failure"):
            self.create_item(business, "触发器失败的虚构事项")
        self.assertEqual(business.rev(), 0)
        self.assertEqual(business.c.execute("SELECT count(*) FROM items").fetchone()[0], 0)
        self.assertEqual(business.c.execute("SELECT count(*) FROM decision_log").fetchone()[0], 0)
        self.assertEqual(business.c.execute("SELECT count(*) FROM command_receipts").fetchone()[0], 0)

        business.c.execute("DROP TRIGGER fail_receipt")
        self.assertEqual(business.c.execute("SELECT count(*) FROM change_log").fetchone()[0], 0)
        committed = self.create_item(business, "恢复后可重试的虚构事项")
        self.assertEqual(committed["revision"], 1)
        self.assertEqual(
            business.query("item", id=committed["itemId"])["records"][0]["title"],
            "恢复后可重试的虚构事项",
        )

    def test_historical_writers_keep_their_version_guards(self):
        # Minimal version markers exercise constructor compatibility only, never a migration.
        for writer, versions in ((Service, (6, 7, 8, 9, 10)), (Business, (7, 8, 9)),
                                 (ActionBusiness, (9,)), (GatewayBusiness, (10,))):
            for version in range(6, 12):
                with self.subTest(writer=writer.__name__, version=version):
                    path = self.root / f"compat-{version}.sqlite"
                    with closing(sqlite3.connect(path)) as db:
                        db.execute(f"PRAGMA user_version={version}")
                    if version in versions:
                        writer(path).c.close()
                    else:
                        self.assert_init_rejected(path, ValueError, "requires|mismatch", writer)

    def test_legacy_and_future_schema_versions_fail_closed(self):
        for version, message in ((9, "requires v0.10"), (11, "schema version mismatch")):
            with self.subTest(version=version):
                path = self.root / f"version-{version}.sqlite"
                with closing(sqlite3.connect(path)) as db:
                    db.execute(f"PRAGMA user_version={version}")
                self.assert_init_rejected(path, ValueError, message)
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], version)
                    self.assertEqual(
                        db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),
                        [],
                    )

    def test_backup_protects_existing_files_and_rejects_incompatible_sources(self):
        source = self.make_database()
        before = source.read_bytes()
        with self.assertRaises(FileExistsError):
            snapshot(source, source)
        self.assertEqual(source.read_bytes(), before)
        dest = self.root / "restored.sqlite"
        sidecar = self.root / "restored.sqlite-wal"
        sidecar.write_bytes(b"synthetic")
        with self.assertRaises(FileExistsError):
            snapshot(source, dest)
        self.assertEqual(sidecar.read_bytes(), b"synthetic")
        self.assertFalse(dest.exists())
        with closing(sqlite3.connect(source)) as db:
            db.execute("PRAGMA user_version=11")
        with self.assertRaisesRegex(ValueError, "v0.10"):
            snapshot(source, self.root / "wrong.sqlite")
        self.assertFalse((self.root / "wrong.sqlite").exists())

    def test_missing_objects_are_not_a_usable_v010_snapshot(self):
        for i, statement in enumerate((
            "DROP TABLE calendar_events",
            "ALTER TABLE actions RENAME COLUMN title TO lost_title",
            "DROP TRIGGER track_general_rules_update",
        )):
            with self.subTest(statement=statement):
                path = self.make_database(f"partial-{i}.sqlite")
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute(statement)
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                target = self.root / f"bad-{i}.sqlite"
                with self.assertRaisesRegex(ValueError, "schema"):
                    snapshot(path, target)
                self.assertFalse(target.exists())

    def test_same_named_objects_cannot_hide_changed_behavior(self):
        cases = {
            "trigger": """DROP TRIGGER track_general_rules_update;
                CREATE TRIGGER track_general_rules_update AFTER UPDATE ON general_rules
                BEGIN SELECT 1; END;""",
            "view": "DROP VIEW action_pool; CREATE VIEW action_pool AS SELECT * FROM actions WHERE 0;",
            "index": "DROP INDEX calendar_start; CREATE INDEX calendar_start ON calendar_events(id);",
            "extra-trigger": "CREATE TRIGGER stale_hook AFTER UPDATE ON ACTIONS BEGIN SELECT 1; END;",
        }
        for name, statements in cases.items():
            with self.subTest(name=name):
                path = self.make_database(name + ".sqlite")
                with closing(sqlite3.connect(path)) as db:
                    db.executescript(statements)
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                target = self.root / (name + "-out.sqlite")
                with self.assertRaisesRegex(ValueError, "schema"):
                    snapshot(path, target)
                self.assertFalse(target.exists())

    def test_restore_sidecar_appearing_during_validation_stops_publication(self):
        source = self.make_database()
        target = self.root / "private.sqlite"
        journal = self.root / "private.sqlite-journal"

        def competing_writer(db):
            validate(db)
            journal.write_bytes(b"competing journal")

        with patch("tools.db_snapshot.validate", side_effect=competing_writer):
            with self.assertRaises(FileExistsError):
                snapshot(source, target)
        self.assertFalse(target.exists())
        self.assertEqual(journal.read_bytes(), b"competing journal")

    def test_integrity_and_foreign_key_checks_cover_different_damage(self):
        path = self.make_database()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE fk_parent(id TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE fk_child(parent_id TEXT REFERENCES fk_parent(id))")
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("INSERT INTO fk_child VALUES('missing-parent')")
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertTrue(db.execute("PRAGMA foreign_key_check").fetchall())

        with self.assertRaisesRegex(ValueError, "foreign key"):
            snapshot(path, self.root / "bad.sqlite")
        self.assertFalse((self.root / "bad.sqlite").exists())

        corrupt = self.root / "corrupt.sqlite"
        corrupt.write_bytes(b"not a SQLite database")
        self.assert_init_rejected(corrupt, sqlite3.DatabaseError, "")
        self.assert_init_rejected(corrupt, sqlite3.DatabaseError, "", Review)
        self.assertEqual(corrupt.read_bytes(), b"not a SQLite database")


if __name__ == "__main__":
    unittest.main()
