"""Force interleavings against real SQLite transactions, never a remote model."""
import sqlite3
import unittest
from unittest.mock import patch

import test_gateway_rc1 as base
from chat_queue import history, init_queue, step, submit
from gateway import GatewayBusiness, ModelError
from server import make_server


class SettlementTests(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        init_queue(self.db)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)
        self.job = submit(self.db, {'text': '原话', 'requestId': 'one'})['jobId']

    def result(self):
        return self.b.chat_job(self.job), history(self.db)['messages'][0]

    def expire(self):
        self.b.c.execute("UPDATE ai_jobs SET lease_until='2000-01-01' WHERE id=?", (self.job,))

    def test_new_attempt_keeps_its_failure_when_old_call_returns(self):
        snapshots = []

        def newer(*_):
            raise ModelError('network', 'synthetic')

        def old(*_):
            self.expire()
            step(self.db, newer)
            snapshots.append(self.result())
            raise ModelError('auth', 'late')

        self.assertFalse(step(self.db, old))
        job, delivery = self.result()
        self.assertEqual(job['attempt'], 2)
        self.assertEqual(delivery['errorCode'], 'network')
        self.assertEqual(delivery['errorSerial'], 1)
        self.assertEqual(snapshots, [(job, delivery)])

    def test_expiry_alone_disqualifies_failure_even_without_a_new_owner(self):
        def expired(*_):
            self.expire()
            raise ModelError('auth', 'late')

        self.assertFalse(step(self.db, expired))
        job, delivery = self.result()
        self.assertEqual(job['status'], 'running')
        self.assertIsNone(delivery['errorCode'])
        self.assertTrue(step(self.db, lambda *_: {'content': '接管'}))
        self.assertEqual(self.result()[0]['attempt'], 2)

    def test_failure_and_delivery_backoff_roll_back_together(self):
        self.b.c.execute("""CREATE TRIGGER fail_delivery BEFORE UPDATE ON chat_delivery
                          BEGIN SELECT RAISE(ABORT,'injected'); END""")

        def fail(*_):
            raise ModelError('auth', 'synthetic')

        with self.assertRaisesRegex(sqlite3.IntegrityError, 'injected'):
            step(self.db, fail)
        job, delivery = self.result()
        self.assertEqual(job['status'], 'running')
        self.assertIsNotNone(job['lease_token'])
        self.assertIsNone(delivery['errorCode'])
        self.b.c.execute('DROP TRIGGER fail_delivery')
        self.expire()
        self.assertTrue(step(self.db, lambda *_: {'content': '重试'}))

    def test_no_commit_if_delivery_cannot_be_settled(self):
        self.b.c.execute("""CREATE TRIGGER fail_clear BEFORE UPDATE OF error_code ON chat_delivery
                          WHEN NEW.error_code IS NULL BEGIN SELECT RAISE(ABORT,'injected'); END""")
        result = base.Tests.model(self, [{'type': 'createItem', 'payload': {'title': '事务'}}])
        self.assertFalse(step(self.db, result))
        self.assertEqual(self.b.rev(), 0)
        self.assertFalse(self.b.rows('SELECT id FROM items'))
        self.assertFalse(self.b.rows('SELECT id FROM decision_log'))
        job, delivery = self.result()
        self.assertEqual(job['status'], 'retry')
        self.assertEqual(delivery['errorCode'], 'processing')

    def test_save_failure_before_and_after_replace(self):
        cfg = self.db.with_suffix('.json')
        server = make_server(self.db, config_path=cfg)
        self.addCleanup(server.server_close)
        server.worker.close()  # deterministic scheduling, inspect the intermediate states
        first = lambda *_: {'content': 'A'}
        second = lambda *_: {'content': 'B'}
        with server.config_lock:
            server.publish_config({'model': 'A'}, first)
            with patch('server.os.replace', side_effect=OSError('cannot replace')):
                with self.assertRaises(OSError):
                    server.publish_config({'model': 'B'}, second)
            self.assertIs(server.model, first)
            self.assertEqual(server.config_generation, 1)
            with patch('server.reset_errors', side_effect=sqlite3.OperationalError('locked')):
                with self.assertRaises(sqlite3.OperationalError):
                    server.publish_config({'model': 'B'}, second)
            self.assertIsNone(server.model)
            self.assertTrue(server.config_error)
        self.assertFalse(step(self.db, runtime=server))
        self.assertEqual(self.result()[0]['attempt'], 0)
        with server.config_lock:
            server.publish_config({'model': 'B'}, second)
        self.assertTrue(step(self.db, runtime=server))
        self.assertEqual(self.result()[0]['reply'].splitlines()[0], 'B')
