"""Model configuration race regressions over real HTTP, SQLite and Worker."""
from contextlib import closing
import json
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]
import server as server_module
from gateway import ModelError, execute_claimed_chat
from server import make_server


def proposal(title, reply):
    args = {"commands": [{"type": "createItem", "payload": {"title": title}}],
            "reason": "合成回归夹具", "reply": reply}
    return {"content": None, "tool_calls": [{"id": "fixture", "type": "function",
            "function": {"name": "apply_changes", "arguments": json.dumps(args, ensure_ascii=False)}}]}


class ModelSwitchHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "fixture.sqlite"
        self.config = Path(self.tmp.name) / "model-config.json"
        shutil.copyfile(ROOT / "weibu-v0.10.sqlite", self.db)
        self.models, self.servers = {}, []
        self.model_patch = patch.object(server_module, "Model", side_effect=self.make_model)
        self.model_patch.start()

    def tearDown(self):
        for server in list(self.servers):
            self.stop(server)
        self.model_patch.stop()
        self.tmp.cleanup()

    def make_model(self, endpoint, model, key):
        return self.models[model]  # Synthetic callables; endpoint is never contacted.

    def start(self, model=None):
        server = make_server(self.db, model=model, config_path=self.config)
        self.servers.append(server)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .03}, daemon=True).start()
        return server

    def stop(self, server):
        if server in self.servers:
            server.shutdown()
            server.server_close()
            self.servers.remove(server)

    def http(self, server, path, payload=None, expected=200):
        headers = {"X-Weibu-Session": server.token}
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}",
                                         data=data, headers=headers,
                                         method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(request, timeout=2) as response:
                status, body = response.status, json.load(response)
        except urllib.error.HTTPError as error:
            status, body = error.code, json.load(error)
        self.assertEqual(status, expected, body)
        return body

    def save(self, server, name):
        return self.http(server, "/api/model-config", {
            "endpoint": f"https://{name.lower()}.invalid/v1/chat/completions",
            "model": name, "key": "synthetic-key",
        })

    def submit(self, server, request_id):
        revision = self.http(server, "/api/state")["revision"]
        return self.http(server, "/api/chat-submit", {
            "requestId": request_id, "text": f"合成消息 {request_id}",
            "expectedRevision": revision, "refs": [], "context": {"source": "business"},
        })

    def history(self, server):
        return self.http(server, "/api/chat-history")["messages"]

    def wait_history(self, server, predicate, timeout=3.5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rows = self.history(server)
            if predicate(rows):
                return rows
            time.sleep(.01)
        self.fail(f"HTTP history did not reach expected state: {self.history(server)!r}")

    def item_titles(self):
        with closing(sqlite3.connect(self.db)) as db:
            return [row[0] for row in db.execute(
                "SELECT title FROM items WHERE status!='deleted' ORDER BY rowid")]

    @staticmethod
    def auth_pair(calls, entered, release):
        def model_a(messages, tools):
            calls["A"] += 1
            entered.set()
            if not release.wait(3):
                raise AssertionError("test did not release model A")
            raise ModelError("auth", "synthetic A failure", 401)

        def model_b(messages, tools):
            calls["B"] += 1
            return {"content": "B 已处理"}
        return model_a, model_b

    def failure_timing(self, save_before_failure):
        entered, release = threading.Event(), threading.Event()
        calls = {"A": 0, "B": 0}
        model_a, model_b = self.auth_pair(calls, entered, release)
        self.models.update(A=model_a, B=model_b)
        server = self.start(model_a)
        try:
            first = self.submit(server, "failure-first")
            self.assertTrue(entered.wait(2))
            second = self.submit(server, "failure-second")
            if save_before_failure:
                self.save(server, "B")
            release.set()
            if not save_before_failure:
                self.wait_history(server, lambda rows: bool(rows) and rows[0]["errorCode"] == "auth")
                self.save(server, "B")
            rows = self.wait_history(server, lambda rs: len(rs) == 2 and
                                      all(r["status"] == "succeeded" for r in rs))
            self.assertEqual([r["jobId"] for r in rows], [first["jobId"], second["jobId"]])
            self.assertEqual(calls, {"A": 1, "B": 2})
            self.assertEqual(self.item_titles(), [])
        finally:
            release.set()

    def test_replace_before_first_dispatch_does_not_contact_old_provider(self):
        def pause_before_dispatch(*args):
            entered.set()
            if not release.wait(5):
                raise AssertionError("dispatch not released")
            return execute_claimed_chat(*args)

        self.models["B"] = lambda *_: calls.append("B") or {"content": "B"}
        for queued in (True, False):
            with self.subTest(queued=queued):
                entered, release = threading.Event(), threading.Event()
                calls = []
                server = self.start(lambda *_: calls.append("A") or {"content": "A"})
                try:
                    owner = "chat_queue" if queued else "gateway"
                    path = "/api/chat-submit" if queued else "/api/chat"
                    payload = {"requestId": path, "text": "领取后切换",
                               "expectedRevision": self.http(server, "/api/state")["revision"]}
                    result = []
                    with patch(owner + ".execute_claimed_chat", side_effect=pause_before_dispatch):
                        thread = threading.Thread(target=lambda: result.append(self.http(server, path, payload)))
                        thread.start()
                        try:
                            self.assertTrue(entered.wait(3))
                            self.save(server, "B")
                        finally:
                            release.set()
                            thread.join(5)
                        self.assertEqual(len(result), 1)
                        if queued:
                            self.wait_history(server, lambda rs: rs[0]["status"] == "succeeded")
                            self.assertEqual(calls, ["B"])
                        else:
                            self.assertEqual(result[0]["jobStatus"], "retry")
                            self.assertEqual(calls, [])  # Never turn a manual retry into automatic delivery.
                finally:
                    self.stop(server)

    def test_new_config_saved_before_old_auth_failure(self):
        self.failure_timing(save_before_failure=True)

    def test_new_config_saved_after_old_auth_failure(self):
        self.failure_timing(save_before_failure=False)

    def test_a_to_b_to_a_creates_a_fresh_generation_even_for_reused_model(self):
        entered, release = threading.Event(), threading.Event()
        calls = {"A": 0, "B": 0}

        def model_a(messages, tools):
            calls["A"] += 1
            if calls["A"] == 1:
                entered.set()
                if not release.wait(3):
                    raise AssertionError("test did not release model A")
                raise ModelError("auth", "synthetic old A failure", 401)
            return {"content": "A 已处理"}

        def model_b(messages, tools):
            calls["B"] += 1
            return {"content": "B 不应处理"}

        self.models.update(A=model_a, B=model_b)
        server = self.start(model_a)
        try:
            first = self.submit(server, "aba-first")
            self.assertTrue(entered.wait(2))
            second = self.submit(server, "aba-second")
            self.save(server, "B")
            self.save(server, "A")  # Model factory returns the exact same A callable.
            release.set()
            rows = self.wait_history(server, lambda rs: len(rs) == 2 and
                                     all(r["status"] == "succeeded" for r in rs))
            self.assertEqual([r["jobId"] for r in rows], [first["jobId"], second["jobId"]])
            self.assertEqual(calls, {"A": 3, "B": 0})
        finally:
            release.set()

    def test_repeated_cutovers_drain_both_inputs_after_the_last_save(self):
        entered, release = threading.Event(), threading.Event()
        calls = {'A': 0, 'B': 0}
        model_a, model_b = self.auth_pair(calls, entered, release)
        self.models.update(A=model_a, B=model_b)
        server = self.start(model_a)
        try:
            self.submit(server, 'burst-1')
            self.assertTrue(entered.wait(3))
            self.submit(server, 'burst-2')
            for name in ['B', 'A'] * 5 + ['B']:
                self.save(server, name)
            self.assertEqual(calls, {'A': 1, 'B': 0})
            release.set()
            self.wait_history(server, lambda rows: len(rows) == 2 and
                              all(r['status'] == 'succeeded' for r in rows))
            self.assertEqual(calls, {'A': 1, 'B': 2})
        finally:
            release.set()

    def test_inflight_tool_frames_never_switch_providers(self):
        calls = []

        def first(messages, tools):
            calls.append('A')
            if len(calls) == 1:
                self.save(server, 'B')
                return {'tool_calls': [{'id': 'read', 'type': 'function', 'function': {
                    'name': 'get_context', 'arguments': '{"scene":"plan"}'}}]}
            return {'content': 'A 已处理'}

        def second(messages, tools):
            calls.append('B')
            self.assertNotIn('tool', [m['role'] for m in messages])
            return {'content': 'B 已处理'}

        self.models.update(A=first, B=second)
        server = self.start(first)
        self.submit(server, 'turn-1')
        self.submit(server, 'turn-2')
        self.wait_history(server, lambda rows: len(rows) == 2 and
                          all(r['status'] == 'succeeded' for r in rows))
        self.assertEqual(calls, ['A', 'A', 'B'])

    def test_same_value_resave_retries_blocked_attempt(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        def model_a(messages, tools):
            calls.append("A")
            if len(calls) == 1:
                entered.set()
                if not release.wait(3):
                    raise AssertionError("test did not release model A")
                raise ModelError("auth", "synthetic A failure", 401)
            return {"content": "A 重试成功"}

        self.models["A"] = model_a
        server = self.start(model_a)
        self.save(server, "A")
        submitted = self.submit(server, "same-value")
        self.assertTrue(entered.wait(2))
        release.set()
        self.wait_history(server, lambda rows: bool(rows) and rows[0]["errorCode"] == "auth")
        self.save(server, "A")
        rows = self.wait_history(server, lambda rs: bool(rs) and rs[0]["status"] == "succeeded")
        self.assertEqual(rows[0]["jobId"], submitted["jobId"])
        self.assertEqual(calls, ["A", "A"])

    def test_restart_preserves_current_config_auth_error_until_resave(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        def model_b(messages, tools):
            calls.append("B")
            if len(calls) == 1:
                entered.set()
                if not release.wait(3):
                    raise AssertionError("test did not release model B")
                raise ModelError("auth", "synthetic current B failure", 401)
            return {"content": "B 已处理"}

        self.models["B"] = model_b
        server = self.start()
        try:
            self.save(server, "B")
            first = self.submit(server, "restart-first")
            self.assertTrue(entered.wait(2))
            second = self.submit(server, "restart-second")
            release.set()
            self.wait_history(server, lambda rows: bool(rows) and rows[0]["errorCode"] == "auth")
            self.stop(server)
            server = self.start()
            config = self.http(server, "/api/model-config")
            self.assertTrue(config["configured"])
            self.assertEqual(config["model"], "B")
            self.assertEqual(self.history(server)[0]["errorCode"], "auth")
            self.assertEqual(calls, ["B"])
            self.save(server, "B")
            rows = self.wait_history(server, lambda rs: len(rs) == 2 and
                                     all(r["status"] == "succeeded" for r in rs))
            self.assertEqual([r["jobId"] for r in rows], [first["jobId"], second["jobId"]])
            self.assertEqual(calls, ["B", "B", "B"])
        finally:
            release.set()

    def test_late_old_success_commits_once_and_next_job_uses_new_model(self):
        entered, release = threading.Event(), threading.Event()
        calls = {"A": 0, "B": 0}

        def model_a(messages, tools):
            calls["A"] += 1
            entered.set()
            if not release.wait(3):
                raise AssertionError("test did not release model A")
            return proposal("迟到的 A 提案", "A 的最终回复")

        def model_b(messages, tools):
            calls["B"] += 1
            return {"content": "B 的回复"}

        self.models.update(A=model_a, B=model_b)
        server = self.start(model_a)
        try:
            first = self.submit(server, "late-first")
            self.assertTrue(entered.wait(2))
            second = self.submit(server, "late-second")
            self.save(server, "B")
            release.set()
            rows = self.wait_history(server, lambda rs: len(rs) == 2 and
                                     all(r["status"] == "succeeded" for r in rs))
            self.assertEqual([r["jobId"] for r in rows], [first["jobId"], second["jobId"]])
            self.assertIn("A 的最终回复", rows[0]["reply"])
            self.assertIn("B 的回复", rows[1]["reply"])
            self.assertEqual(self.item_titles(), ["迟到的 A 提案"])
            self.assertEqual(calls, {"A": 1, "B": 1})
        finally:
            release.set()

    def test_permission_tightening_while_model_runs_prevents_old_write(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        def model_a(messages, tools):
            calls.append(1)
            if len(calls) == 1:
                entered.set()
                if not release.wait(3):
                    raise AssertionError("test did not release model A")
            return proposal("权限收紧后的旧提案", "模型声称已创建")

        self.models["A"] = model_a
        server = self.start(model_a)
        try:
            submitted = self.submit(server, "permission-race")
            self.assertTrue(entered.wait(2))
            state = self.http(server, "/api/ai-permissions")
            policy = dict(state["permissions"])
            policy["intake"] = "deny"
            result = self.http(server, "/api/ai-permissions", {
                "permissions": policy, "expectedRevision": state["revision"],
            })
            self.assertEqual(result["permissions"]["intake"], "deny")
            release.set()
            self.wait_history(server, lambda rows: bool(rows) and rows[0]["errorCode"] == "stale")
            self.save(server, "A")  # Wake the retry; do not wait through its backoff.
            rows = self.wait_history(server, lambda rs: bool(rs) and rs[0]["status"] == "succeeded")
            self.assertEqual(rows[0]["jobId"], submitted["jobId"])
            self.assertIn("当前 AI 权限禁止", rows[0]["reply"])
            self.assertEqual(self.item_titles(), [])
            self.assertEqual(calls, [1, 1])
        finally:
            release.set()

    def test_http_cancel_rejects_running_job_but_cancels_queued_job(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        def model_a(messages, tools):
            calls.append("A")
            entered.set()
            if not release.wait(3):
                raise AssertionError("test did not release model A")
            return proposal("运行中的请求仍完成", "A 已完成")

        self.models["A"] = model_a
        server = self.start()
        try:
            queued = self.submit(server, "cancel-queued")
            result = self.http(server, "/api/chat-jobs", {"id": queued["jobId"], "action": "cancel"})
            self.assertEqual(result["jobStatus"], "cancelled")
            self.save(server, "A")
            running = self.submit(server, "cancel-running")
            self.assertTrue(entered.wait(2))
            error = self.http(server, "/api/chat-jobs", {
                "id": running["jobId"], "action": "cancel",
            }, expected=409)
            self.assertIn("cannot be cancelled", error["error"])
            self.assertEqual(calls, ["A"])
            release.set()
            self.wait_history(server, lambda rs: bool(rs) and
                              rs[0]["jobId"] == running["jobId"] and rs[0]["status"] == "succeeded")
            with closing(sqlite3.connect(self.db)) as db:
                statuses = dict(db.execute("SELECT id,status FROM ai_jobs"))
            self.assertEqual(statuses[queued["jobId"]], "cancelled")
            self.assertEqual(statuses[running["jobId"]], "succeeded")
            self.assertEqual(self.item_titles(), ["运行中的请求仍完成"])
        finally:
            release.set()


if __name__ == "__main__":
    unittest.main(verbosity=2)
