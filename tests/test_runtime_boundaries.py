"""Protocol checks must survive Python's optimized mode used by some hosts."""
import json
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import test_gateway_rc1 as base
from chat_queue import init_queue, submit
from gateway import GatewayBusiness, run_chat
from server import make_server


class RuntimeBoundaries(unittest.TestCase):
    req = base.Tests.req
    state = base.Tests.state

    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        init_queue(self.db)

    def test_sent_at_requires_an_offset(self):
        with self.assertRaises(ValueError):
            submit(self.db, self.req(context={'sentAt': '2026-12-10T10:00:00'}))
        b = GatewayBusiness(self.db)
        self.addCleanup(b.c.close)
        self.assertFalse(b.rows('SELECT * FROM raw_inputs'))
        self.assertTrue(submit(self.db, self.req(context={'sentAt': '2026-12-10T10:00:00+08:00'}))['persisted'])

    def test_unadvertised_context_is_rejected(self):
        seen = []
        def model(messages, tools):
            if not seen:
                seen.append('first')
                return base.call('get_context', {'scene': 'unknown_scene'})
            seen.append(json.loads(messages[-1]['content']))
            return {'content': '结束查询'}
        run_chat(self.db, self.req(), model)
        self.assertEqual(set(seen[1]), {'error'})

    def test_body_limit_and_object_shape_checked_before_dispatch(self):
        server = make_server(self.db)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}/api/chat-submit'
        headers = {'Content-Type': 'application/json', 'X-Weibu-Session': server.token}
        for body in (b'{"text":"test"}'.ljust(200001), b'[]'):
            with self.subTest(length=len(body)):
                with self.assertRaises(urllib.error.HTTPError) as exc:
                    urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=3).close()
                self.assertEqual(exc.exception.code, 400)
        b = GatewayBusiness(self.db)
        self.addCleanup(b.c.close)
        self.assertFalse(b.rows('SELECT * FROM raw_inputs'))


class OptimizedMode(unittest.TestCase):
    def test_same_contract_with_asserts_disabled(self):
        result = subprocess.run(
            [sys.executable, '-B', '-O', '-m', 'unittest', 'test_runtime_boundaries.RuntimeBoundaries'],
            cwd=Path(__file__).resolve().parent, text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
