"""Protocol checks must survive Python's optimized mode used by some hosts."""
import http.client
import json
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import Mock, patch

import test_gateway_rc1 as base
from chat_queue import init_queue, submit
from gateway import GatewayBusiness, run_chat
from server import Handler, _bind_loopback, make_server


class BrowserPortTests(unittest.TestCase):
    def test_random_port_retried_before_startup_but_explicit_port_preserved(self):
        blocked, usable = Mock(server_port=2049), Mock(server_port=50001)
        with patch('server.LocalServer', side_effect=[blocked, usable]) as bind:
            self.assertIs(_bind_loopback(0), usable)
            blocked.server_close.assert_called_once_with()
            usable.server_close.assert_not_called()
            self.assertEqual(bind.call_count, 2)
            bind.assert_called_with(('127.0.0.1', 0), Handler)
        with patch('server.LocalServer', return_value=blocked) as bind:
            self.assertIs(_bind_loopback(2049), blocked)
            bind.assert_called_once_with(('127.0.0.1', 2049), Handler)

    def test_repeated_blocked_ports_are_closed_and_retries_are_bounded(self):
        with patch('server.LocalServer', return_value=Mock(server_port=6000)) as bind:
            with self.assertRaisesRegex(OSError, 'browser-compatible'):
                _bind_loopback(0)
            self.assertEqual(bind.call_count, 8)
            self.assertEqual(bind.return_value.server_close.call_count, bind.call_count)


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

    def test_only_client_disconnects_are_handled_while_writing_response(self):
        handler = Mock()
        for failure in (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            handler.close_connection = False
            handler.wfile.write.side_effect = failure()
            Handler.finish_reply(handler, b'{}')
            self.assertTrue(handler.close_connection)
        handler.wfile.write.side_effect = ValueError('unrelated error')
        with self.assertRaisesRegex(ValueError, 'unrelated'):
            Handler.finish_reply(handler, b'{}')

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
                result = json.load(exc.exception)
                self.assertFalse(result['ok'])
                if len(body) > 200000:
                    self.assertIn('过长', result['error'])
        # Even a client waiting for a response before uploading anything must
        # receive a rejection. The declared length must never drive allocation.
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
        try:
            conn.request('POST', '/api/chat-submit', headers={**headers, 'Content-Length': '9999999999'})
            reply = conn.getresponse()
            self.assertEqual(reply.status, 400)
            self.assertFalse(json.load(reply)['ok'])
        finally:
            conn.close()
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
