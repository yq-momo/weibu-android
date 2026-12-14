"""Old and partly upgraded installations, always on synthetic disposable SQLite files."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]

import upgrade_guard as guard
from chat_queue import submit, history
from gateway import GatewayBusiness
from release_info import record_feedback
from server import _setup_database, make_server


class UpgradeGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "weibu.sqlite"
        self.backup = self.root / "upgrade" / guard.SNAPSHOT
        shutil.copyfile(ROOT / "weibu-v0.10.sqlite", self.path)

    def seed_user(self):
        _setup_database(self.path)
        b = GatewayBusiness(self.path)
        try:
            b.command("createSingleAction", dict(title="留下这一条", minutes=25), "op1", b.rev())
            b.set_permissions({**b.permissions(), "planning":"deny"}, b.rev())
        finally:
            b.c.close()
        submit(self.path, dict(text="保留消息", requestId="fixture-11", conversationId="other"))
        record_feedback(self.path, {"id":"old", "text":"建议"}, {"versionCode":7,"versionName":"rc7"})

    def state(self, path=None):
        with closing(sqlite3.connect(path or self.path)) as db:
            return (guard._check(db), guard._installed(db),
                    db.execute("SELECT title FROM actions").fetchall(),
                    db.execute("SELECT * FROM product_feedback").fetchall(),
                    db.execute("SELECT * FROM ai_permission_history").fetchall(),
                    db.execute("SELECT * FROM command_receipts").fetchall(),
                    history(path or self.path, "other")["messages"])

    def test_old_version_and_repeated_upgrades_preserve_user_state_and_dont_replace_config(self):
        self.seed_user()
        config = self.root / "model-config.json"
        config.write_bytes(b"synthetic-config")
        before = self.state()
        self.assertTrue(guard.initialize(self.path, 8, _setup_database))
        self.assertEqual(self.state(self.backup), before)
        self.assertEqual(self.state(), (before[0], 8, *before[2:]))
        first = self.backup.read_bytes()
        record_feedback(self.path, {"id":"new", "text":"继续"}, {"versionCode":8,"versionName":"test"})
        next_state = self.state()
        guard.initialize(self.path, 8, _setup_database)
        self.assertEqual(first, self.backup.read_bytes())
        guard.initialize(self.path, 11, _setup_database)
        self.assertEqual(self.state(self.backup), next_state)
        self.assertEqual(self.state(), (next_state[0], 11, *next_state[2:]))
        self.assertEqual(config.read_bytes(), b"synthetic-config")
        self.assertEqual([p.name for p in self.backup.parent.iterdir()], [guard.SNAPSHOT])

    def test_fresh_install_is_checked_and_older_binary_cannot_open_updated_state(self):
        self.assertFalse(guard.initialize(self.path, 8, _setup_database, fresh=True))
        self.assertFalse(self.backup.exists())
        with self.assertRaisesRegex(ValueError, "newer version"):
            guard.initialize(self.path, 7, _setup_database)
        self.assertFalse(self.backup.exists())
        with self.assertRaisesRegex(ValueError, "newer version"):
            make_server(self.path, version_code=7, android_fresh=False)
        server = make_server(self.path, version_code=8, android_fresh=False)
        server.server_close()

    def test_wal_and_failed_staging_never_lose_committed_rows(self):
        self.seed_user()
        with closing(sqlite3.connect(self.path)) as peer:
            self.assertEqual(peer.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            with peer:
                peer.execute("UPDATE product_feedback SET text='在日志中'")
            before = self.state()

            def crash(work):
                self.assertNotEqual(self.path, work)
                with closing(sqlite3.connect(work)) as db, db:
                    db.execute("DELETE FROM product_feedback")
                raise RuntimeError("simulated crash")

            with self.assertRaisesRegex(RuntimeError, "simulated crash"):
                guard.initialize(self.path, 8, crash)
            self.assertEqual(self.state(), before)
            self.assertEqual(self.state(self.backup), before)
            guard.initialize(self.path, 8, _setup_database)
            self.assertEqual(self.state(), (before[0], 8, *before[2:]))

    def test_overwrite_even_with_same_row_count_stops_before_commit(self):
        self.seed_user()
        before = self.state()

        def corrupt(work):
            with closing(sqlite3.connect(work)) as db, db:
                db.execute("UPDATE product_feedback SET text='错误替换'")

        with self.assertRaisesRegex(ValueError, "lost existing"):
            guard.initialize(self.path, 8, corrupt)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.state(self.backup), before)

    def test_duplicate_rows_and_unused_columns_are_also_preserved(self):
        self.seed_user()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE extra(text TEXT, value BLOB)")
            db.executemany("INSERT INTO extra VALUES(?,?)", [("原文", None)] * 2 + [("另一条", None)])
            db.execute("CREATE TABLE optional_notes(id INTEGER, body TEXT)")

        def stage(sql):
            def alter(work):
                with closing(sqlite3.connect(work)) as db, db:
                    db.execute(sql)
            return alter

        with self.assertRaisesRegex(ValueError, "lost existing"):
            guard.initialize(self.path, 8, stage("UPDATE extra SET text='另一条' WHERE rowid=1"))
        with self.assertRaisesRegex(ValueError, "removed existing columns"):
            guard.initialize(self.path, 8, stage("ALTER TABLE optional_notes DROP COLUMN body"))
        guard.initialize(self.path, 8, stage("INSERT INTO extra VALUES('原文', NULL)"))
        for path, count in ((self.backup, 2), (self.path, 3)):
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM extra WHERE text='原文'").fetchone(), (count,))
                self.assertEqual(db.execute("SELECT body FROM optional_notes").fetchall(), [])

    def test_no_space_unknown_schema_or_lost_file_do_not_start_from_empty(self):
        self.seed_user()
        before = self.state()
        with patch.object(guard.shutil, "disk_usage") as disk:
            disk.return_value.free = 0
            with self.assertRaises(OSError):
                guard.initialize(self.path, 8, _setup_database)
        self.assertEqual(self.state(), before)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA user_version=11")
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            guard.initialize(self.path, 8, _setup_database)
        missing = self.root / "lost.sqlite"
        with self.assertRaises(FileNotFoundError):
            guard.initialize(missing, 8, _setup_database)
        self.assertFalse(missing.exists())
        self.assertFalse(self.backup.exists())
