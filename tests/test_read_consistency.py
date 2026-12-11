"""Adversarial schedules on real SQLite connections and synthetic model calls."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'modules')]
from gateway import GatewayBusiness, capture_initial_frame, process_chat_job
from preview_fixtures import build_fixture
from read_snapshot import ReadWindow, read_snapshot
from service import Conflict, uid, now
from test_gateway_rc1 import call


class ReadConsistencyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / 'empty.sqlite'
        build_fixture(self.db, 'empty')
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    def save(self):
        saved, _, _ = self.b.save_input({'text': '合成请求', 'expectedRevision': self.b.rev()})
        return saved['jobId']

    def test_snapshot_only_rolls_back_its_own_transaction(self):
        b = self.b
        with self.assertRaisesRegex(RuntimeError, 'injected'):
            with read_snapshot(b.c):
                self.assertTrue(b.c.in_transaction)
                raise RuntimeError('injected')
        self.assertFalse(b.c.in_transaction)
        with b.tx():
            self.assertEqual(b.context_for('plan')['revision'], b.rev())
            with patch.object(b, 'planning_candidates', side_effect=RuntimeError('injected')):
                with self.assertRaisesRegex(RuntimeError, 'injected'):
                    b.context_for('plan')
            self.assertTrue(b.c.in_transaction)

    def interleave_schedule(self, mode):
        b = self.b
        self.assertEqual(b.c.execute('PRAGMA journal_mode=' + mode).fetchone()[0], mode)
        item = b.command('createItem', {'title': '合成事项'}, 'item', b.rev())['itemId']
        action = b.command('createAction', {'itemId': item, 'title': '合成行动'}, 'action', b.rev())['actionId']
        before = b.rev()
        committing, finished = threading.Event(), threading.Event()
        failures = []

        def schedule():
            writer = GatewayBusiness(self.db)
            try:
                writer.c.set_trace_callback(lambda sql: committing.set() if sql == 'COMMIT' else None)
                writer.command('schedule', {'day': writer.today(), 'actionIds': [action]}, 's', writer.rev())
            except BaseException as exc:
                failures.append(exc)
            finally:
                writer.c.close()
                finished.set()

        worker = threading.Thread(target=schedule)
        original = b.planning_candidates

        def pause_after_candidates(*args, **kwargs):
            result = original(*args, **kwargs)
            worker.start()
            self.assertTrue(committing.wait(5))
            if mode == 'wal':
                self.assertTrue(finished.wait(5))
            # DELETE cannot complete the write until this read ends.
            return result

        with patch.object(b, 'planning_candidates', pause_after_candidates):
            context = b.context_for('intake')
        worker.join(6)
        self.assertFalse(worker.is_alive())
        self.assertEqual(failures, [])
        self.assertIn(action, {row['id'] for row in context['candidates']['ready']})
        self.assertNotIn(action, self.scheduled(context))
        self.assertEqual(context['revision'], before)
        self.assertEqual(b.rev(), before + 1)
        self.assertIn(action, self.scheduled(b.context_for('plan')))
        self.assertFalse(b.c.in_transaction)

    @staticmethod
    def scheduled(context):
        return {a for p in context['plans'] for u in p['units'] for a in u['actionIds']}

    def test_wal_read_during_writer_commit(self):
        self.interleave_schedule('wal')

    def test_delete_read_during_writer_commit(self):
        self.interleave_schedule('delete')

    def write_after(self, table, command, payload):
        b = self.b
        b.c.execute('PRAGMA journal_mode=WAL')
        original = b.rows
        writer = GatewayBusiness(self.db)
        self.addCleanup(writer.c.close)
        fired = False

        def rows(sql, params=()):
            nonlocal fired
            result = original(sql, params)
            if not fired and 'FROM ' + table in sql:
                fired = True
                writer.command(command, payload, uid(), writer.rev())
            return result
        return patch.object(b, 'rows', rows)

    def test_query_records_and_revision_share_one_snapshot(self):
        b = self.b
        item = b.command('createItem', {'title': '合成事项'}, 'item', b.rev())['itemId']
        before = b.rev()
        with self.write_after('items', 'setItemScope', {'itemId': item, 'scope': '新范围'}):
            result = b.query('item', id=item)
        self.assertIsNone(result['records'][0]['method_scope'])
        self.assertEqual(result['revision'], before)
        self.assertEqual(b.rev(), before + 1)
        self.assertFalse(b.c.in_transaction)

    def test_initial_frame_uses_one_snapshot(self):
        b = self.b
        stored = b.chat_job(self.save())
        before = b.rev()
        with self.write_after('general_rules', 'setTargetIntensity', {'intensity': 'relaxed'}):
            frame, history, policy, window = capture_initial_frame(
                b, stored, {}, [], stored['text'], {}, False)
        self.assertEqual(history, [])
        self.assertIn('auto=自主', policy)
        self.assertEqual(frame['revision'], before)
        self.assertEqual(frame['current']['revision'], before)
        self.assertEqual(frame['current']['today'], window.today)
        self.assertIsNone(frame['current']['settings']['intensity'])
        self.assertEqual(b.rev(), before + 1)
        self.assertFalse(b.c.in_transaction)

    def test_change_during_initial_read_stops_first_dispatch(self):
        job = self.save()
        self.b.c.execute('PRAGMA journal_mode=WAL')
        original = GatewayBusiness.context_for

        def change(reader, *a, **kw):
            self.b.command('createItem', {'title': '并发写入'}, 'i', self.b.rev())
            return original(reader, *a, **kw)

        with patch.object(GatewayBusiness, 'context_for', change), self.assertRaises(Conflict):
            process_chat_job(self.db, job, lambda *_: self.fail('stale first frame'))
        self.assertEqual(self.b.chat_job(job)['status'], 'retry')

    def test_writer_can_commit_during_model_and_prevent_next_dispatch(self):
        job = self.save()
        self.b.c.execute('PRAGMA journal_mode=DELETE')
        self.b.c.execute('PRAGMA busy_timeout=100')
        calls = []

        def model(messages, tools):
            calls.append(messages[-1])
            self.b.command('createItem', {'title': '并发写入'}, 'i', self.b.rev())
            return call('get_context', {'scene': 'plan'})

        with self.assertRaises(Conflict):
            process_chat_job(self.db, job, model)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.b.chat_job(job)['status'], 'retry')

    def test_local_midnight_dst_and_zone_change(self):
        b = self.b
        with b.operation('user', 'test', uid()), b.tx():
            b.c.execute("UPDATE app_state SET timezone='America/New_York' WHERE id=1")
            window = ReadWindow.capture(b.c, '2026-03-08T05:00:00+00:00')
            self.assertEqual(window.today, '2026-03-08')
            self.assertTrue(window.current(b.c, '2026-03-09T03:59:59.999999+00:00'))
            self.assertFalse(window.current(b.c, '2026-03-09T04:00:00+00:00'))
            b.c.execute("UPDATE app_state SET timezone='UTC',revision=revision+1 WHERE id=1")
            self.assertFalse(window.current(b.c, '2026-03-08T05:00:01+00:00'))

    def insert_expiring_method(self):
        b = self.b
        expiry = '2032-06-02T04:00:00.000000+00:00'
        with b.operation('user', 'test', uid()), b.tx():
            b.c.execute("""INSERT INTO personal_knowledge
                (id,kind,scope,method_key,content,certainty,version,valid_until,updated_at)
                VALUES(?,'rule','all','demo','到期样例','user_stated',1,?,?)""", (uid(), expiry, now()))
            b.c.execute('UPDATE app_state SET revision=revision+1 WHERE id=1')
        return expiry

    def test_pending_approval_uses_explicit_confirmation_after_expiry(self):
        # Characterize the existing approval contract separately from an AI write.
        expiry = self.insert_expiring_method()
        b = self.b
        job = self.save()
        command = {'type': 'setMethod', 'payload': {'scope': 'all', 'key': 'demo', 'content': '确认后修订'}}
        proposal = call('apply_changes', {'commands': [command], 'reason': '合成测试', 'reply': '申请确认'})
        with patch('gateway.now', return_value='2032-06-02T03:59:59.000000+00:00'):
            self.assertTrue(process_chat_job(self.db, job, lambda *_: proposal)['approvalRequired'])
        revision = b.rev()
        with patch('gateway.now', return_value=expiry):
            self.assertTrue(process_chat_job(self.db, job, lambda *_: self.fail('pending'))['approvalRequired'])
            self.assertEqual(b.rev(), revision)
            self.assertEqual(b.resolve_approval(job, True, revision)['status'], 'applied')
            self.assertTrue(b.resolve_approval(job, True, revision)['duplicate'])
            self.assertEqual(b.rev(), revision + 1)

    def test_method_expiry_rejects_write_and_refreshes_same_job(self):
        b = self.b
        expiry = self.insert_expiring_method()
        job = self.save()
        t = '2032-06-02T03:59:59.000000+00:00'

        def expire(messages, tools):
            nonlocal t
            self.assertIn('到期样例', messages[-1]['content'])
            t = expiry
            return call('apply_changes', {'commands': [{'type': 'createItem', 'payload': {'title': '旧决定'}}],
                                          'reason': '合成测试', 'reply': '旧结果'})

        def fresh(messages, tools):
            self.assertNotIn('到期样例', messages[-1]['content'])
            return {'content': '重新取证'}

        with patch('gateway.now', side_effect=lambda: t):
            with self.assertRaises(Conflict):
                process_chat_job(self.db, job, expire)
            self.assertFalse(b.rows('SELECT id FROM items'))
            self.assertEqual(b.chat_job(job)['status'], 'retry')
            self.assertTrue(process_chat_job(self.db, job, fresh)['persisted'])
        self.assertEqual(b.chat_job(job)['attempt'], 2)

    def test_midnight_stops_reuse_before_next_model_call(self):
        job = self.save()
        t = '2032-06-02T15:59:59.000000+00:00'
        calls = []

        def model(messages, tools):
            nonlocal t
            calls.append(json.loads(messages[-1]['content'].split('：', 1)[1])['today'])
            t = '2032-06-02T16:00:00.000000+00:00'
            return call('get_context', {'scene': 'knowledge', 'scope': '测试'})

        with patch('gateway.now', side_effect=lambda: t), self.assertRaises(Conflict):
            process_chat_job(self.db, job, model)
        self.assertEqual(calls, ['2032-06-02'])
        self.assertEqual(self.b.chat_job(job)['status'], 'retry')
