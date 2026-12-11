"""Actions have different eligibility even when the persisted status is identical."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import test_gateway_rc1 as base
from chat_queue import delivery_head, history, init_queue, step, submit
from chat_state import interpret
from gateway import GatewayBusiness
from server import make_server
from service import Conflict


class ChatStateTests(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        init_queue(self.db)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    def enqueue(self, key, **kw):
        return submit(self.db, {'requestId': key, 'text': key, **kw})['jobId']

    def test_lease_boundary_agrees_with_sql_and_list(self):
        job_id = self.enqueue('租约时刻')
        first = self.b.claim(job_id)
        expiry = '2030-01-01T00:00:00.000000+00:00'
        self.b.c.execute('UPDATE ai_jobs SET lease_until=? WHERE id=?', (expiry, job_id))
        for stamp, eligible in [('2029-12-31T23:59:59.999999+00:00', False),
                                (expiry, True), ('2030-01-01T00:00:00.000001+00:00', True)]:
            with self.subTest(stamp=stamp), patch('gateway.now', return_value=stamp):
                row = delivery_head(self.b)
                self.assertEqual(interpret(row, stamp).queue_wait(row, stamp) is None, eligible)
                self.assertEqual(self.b.pending_chat_jobs()[0]['retryable'], eligible)
                self.assertEqual(self.b.chat_job_result(job_id)['retryable'], eligible)
        with patch('service.now', return_value='2029-12-31T23:59:59.999999+00:00'):
            with self.assertRaises(Conflict):
                self.b.claim(job_id)
        with patch('service.now', return_value=expiry):
            second = self.b.claim(job_id)
        self.assertNotEqual(first['lease_token'], second['lease_token'])
        self.assertEqual(second['attempt'], 2)

    def test_processing_error_blocks_fifo_but_not_due_reflection(self):
        reflection = self.enqueue('自省', context={'entry': {'type': 'collaborationReflection'}})
        head = self.enqueue('普通消息')
        self.b.c.execute("UPDATE chat_delivery SET error_code='processing'")
        self.b.c.execute("UPDATE ai_jobs SET available_at='2000-01-01'")
        self.assertEqual(delivery_head(self.b)['id'], head)
        self.assertFalse(step(self.db, lambda *_: self.fail('blocked head')))
        self.assertEqual(self.b.chat_job(head)['attempt'], 0)
        self.b.cancel_chat_job(head)
        row = delivery_head(self.b)
        self.assertEqual(row['id'], reflection)
        self.assertEqual(interpret(row, '1999').queue_wait(row, '1999'), 'backoff')
        self.assertIsNone(interpret(row, '2000-01-01').queue_wait(row, '2000-01-01'))
        self.assertEqual([m['jobId'] for m in history(self.db)['messages']], [reflection])

    def test_pending_rejected_and_inconsistent_approval_are_not_retries(self):
        job_id = self.enqueue('需确认')
        other = self.enqueue('下一条')
        propose = base.Tests.model(self, [{'type': 'setMethod', 'payload':
                                           {'scope': '测试', 'key': '方法', 'content': '示例'}}])
        self.assertTrue(step(self.db, propose))
        self.assertEqual(delivery_head(self.b)['id'], other)
        self.assertTrue(history(self.db)['messages'][0]['approval'])
        self.assertFalse(self.b.chat_job_result(job_id)['retryable'])
        with self.assertRaises(Conflict):
            self.b.cancel_chat_job(job_id)
        self.b.c.execute("UPDATE ai_jobs SET last_error=NULL WHERE id=?", (job_id,))
        self.assertFalse(step(self.db, lambda *_: self.fail('orphan approval')))
        self.assertEqual(self.b.chat_job(job_id)['attempt'], 1)
        with self.assertRaises(Conflict):
            self.b.resolve_approval(job_id, True, self.b.rev())
        self.b.c.execute("UPDATE ai_jobs SET last_error='approval_required' WHERE id=?", (job_id,))
        self.b.resolve_approval(job_id, False, self.b.rev())
        message = history(self.db)['messages'][0]
        self.assertEqual(message['status'], 'cancelled')
        self.assertTrue(message['unread'])
        self.assertFalse(message['approval'])

    def test_restart_preserves_manual_retry_without_reenrolling_it(self):
        # The captureContext receipt is durable evidence of a synchronous input.
        # Existing delivery rows must keep their place and resume after restart.
        manual, _, _ = self.b.save_input({'text': '手动处理', 'requestId': 'manual'})
        interrupted, _, _ = self.b.save_input({'text': '中断的手动任务', 'requestId': 'int',
                                               'expectedRevision': self.b.rev()})
        self.b.claim(interrupted['jobId'])
        queued = self.enqueue('自动处理')
        self.b.claim(queued)
        init_queue(self.db)
        self.assertEqual(delivery_head(self.b)['id'], queued)
        self.assertTrue(step(self.db, lambda *_: {'content': '队列已处理'}))
        self.assertFalse(step(self.db, lambda *_: self.fail('manual input auto-dispatched')))
        self.assertEqual(self.b.chat_job(manual['jobId'])['attempt'], 0)
        self.assertTrue(self.b.chat_job_result(manual['jobId'])['retryable'])
        self.assertTrue(self.b.chat_job_result(interrupted['jobId'])['retryable'])
        self.assertEqual(self.b.chat_job(interrupted['jobId'])['attempt'], 1)
        self.assertIsNone(delivery_head(self.b))
        self.assertFalse(self.b.rows('SELECT * FROM chat_delivery WHERE job_id=?', (manual['jobId'],)))

    def test_existing_migrated_delivery_keeps_block_and_fifo(self):
        # A previous version may already have migrated a synchronous job.
        # Startup must not delete delivery history or reset an existing auth block.
        saved, _, _ = self.b.save_input({'text': '历史原话', 'requestId': 'legacy'})
        job = saved['jobId']
        self.b.c.execute("INSERT INTO chat_delivery(job_id,error_code,error_serial) VALUES(?,'auth',3)", (job,))
        self.enqueue('排在后面')
        init_queue(self.db)
        self.assertEqual(delivery_head(self.b)['id'], job)
        self.assertFalse(step(self.db, lambda *_: self.fail('cannot bypass old block')))
        row = history(self.db)['messages'][0]
        self.assertEqual((row['errorCode'], row['errorSerial']), ('auth', 3))

    def test_http_retry_does_not_override_queue_ownership(self):
        s = make_server(self.db)
        thread = threading.Thread(target=s.serve_forever, kwargs={'poll_interval': .02})
        thread.start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        job_id = self.enqueue('自动处理')
        self.assertTrue(self.b.chat_job_result(job_id)['retryable'])
        url = f'http://127.0.0.1:{s.server_port}/api/chat-jobs'
        get = urllib.request.Request(url, headers={'X-Weibu-Session': s.token})
        with urllib.request.urlopen(get, timeout=3) as resp:
            pending = json.load(resp)['jobs'][0]
        self.assertEqual(set(pending), {'id', 'input', 'recordedAt', 'status',
                                        'attempt', 'requestId', 'retryable'})
        self.assertEqual(pending['input'], '自动处理')
        self.assertEqual(pending['id'], job_id)

        def request(action):
            data = json.dumps({'id': job_id, 'action': action}).encode()
            req = urllib.request.Request(url, data, {'Content-Type': 'application/json',
                                                    'X-Weibu-Session': s.token})
            with urllib.request.urlopen(req, timeout=3) as resp:
                return json.load(resp)
        with self.assertRaises(urllib.error.HTTPError) as error:
            request('retry')
        self.assertEqual(error.exception.code, 409)
        self.assertEqual(request('cancel')['jobStatus'], 'cancelled')
        self.assertEqual(history(self.db)['messages'], [])
