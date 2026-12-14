"""Reopen a populated v0.10 fixture before and after installing runtime extensions."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]

from chat_queue import history, init_queue, submit
from gateway import GatewayBusiness, init_db
from mind_controls import save
from preview_fixtures import copy_empty_seed
from service import uid
from tools.db_snapshot import snapshot, validate


class UpgradeTests(unittest.TestCase):
    def test_populated_legacy_rows_and_pending_messages_survive_reopen_and_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite"
            copy_empty_seed(path)
            # Keep the real schema and commands. Simulate the previous installation
            # by omitting only these new additive extension steps.
            with patch("gateway.mind_controls.install"), patch("gateway.mind_calendar.install"):
                init_db(path)
            init_queue(path)
            old = GatewayBusiness(path)
            try:
                self.assertFalse(old.rows("SELECT name FROM sqlite_schema WHERE name LIKE 'mind_%'"))
                day = old.today()
                op = uid()
                task = dict(title="带回场刊", minutes=15)
                rev = old.rev()
                action = old.command("createSingleAction", task.copy(), op, rev)["actionId"]
                old.command("schedule", dict(actionIds=[action], day=day, baseline=True), uid(), old.rev())
                old.set_permissions({**old.permissions(), "planning":"deny"}, old.rev())
                request = dict(text="回头再看这份场刊", requestId=uid(), conversationId="second")
                job = submit(path, request.copy())["jobId"]
                before = old.rev()
                messages = history(path, "second")["messages"]
                self.assertEqual([m["jobId"] for m in messages], [job])
            finally:
                old.c.close()

            def reopen(target):
                init_db(target)
                init_queue(target)
                with closing(sqlite3.connect(target)) as db:
                    validate(db)
                return GatewayBusiness(target)

            for _ in range(2):
                b = reopen(path)
                try:
                    self.assertEqual(b.rev(), before)
                    self.assertEqual(b.permissions()["planning"], "deny")
                    self.assertEqual(history(path, "second")["messages"], messages)
                    self.assertFalse(history(path, "main")["messages"])
                    self.assertEqual(submit(path, request.copy())["jobId"], job)
                    prior = b.command("createSingleAction", task.copy(), op, rev)
                    self.assertEqual(prior, dict(duplicate=True, revision=rev+1, opId=op))
                    one, = b.state()["actions"]
                    self.assertEqual(one["id"], action)
                    self.assertTrue(one["standalone"])
                    self.assertEqual(b.live(day)[0]["is_baseline"], 1)
                    self.assertEqual(b.rev(), before)
                finally:
                    b.c.close()

            b = reopen(path)
            setting = dict(kind="day", value=dict(day=day, capacityMinutes=45, floorCount=1),
                           expectedRevision=before, opId=uid())
            try:
                save(b, setting)
            finally:
                b.c.close()
            restored = Path(folder) / "restored.sqlite"
            snapshot(path, restored)
            b = reopen(restored)
            try:
                self.assertTrue(save(b, setting)["duplicate"])
                self.assertEqual(b.rev(), before+1)
                self.assertEqual(b.rows("SELECT day, floor_count FROM mind_days"), [{"day":day, "floor_count":1}])
                self.assertEqual(history(restored, "second")["messages"], messages)
                self.assertEqual(b.one("actions", action)["estimated_minutes"], 15)
            finally:
                b.c.close()
