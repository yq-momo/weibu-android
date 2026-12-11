"""The same identifier must not change meaning between preview and approval."""
import json
import unittest

import test_gateway_rc1 as base
from chat_queue import init_queue, step, submit
from gateway import GatewayBusiness, run_chat
from service import Conflict


class ProposalAliasTests(unittest.TestCase):
    model = base.Tests.model
    req = base.Tests.req
    state = base.Tests.state

    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        init_queue(self.db)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)
        self.old = self.b.command('createItem', {'title': '旧事项甲'}, 'old', self.b.rev())['itemId']

    def proposal(self, alias):
        return [
            {'type': 'createItem', 'as': alias, 'payload': {'title': '新事项乙'}},
            {'type': 'finishItem', 'payload': {'itemId': self.old}},
        ]

    def test_collision_is_a_final_non_write_and_fifo_continues(self):
        first = submit(self.db, self.req('新增乙并结束甲'))
        second = submit(self.db, self.req('下一条'))
        self.assertTrue(step(self.db, self.model(self.proposal(self.old), reply='已结束甲')))
        result = self.b.chat_job_result(first['jobId'])
        self.assertFalse(self.b.pending_approvals())
        self.assertIn('未修改业务数据', result['text'])
        self.assertNotIn('已结束甲', result['text'])
        self.assertEqual(self.b.rows('SELECT title,status FROM items'),
                         [{'title': '旧事项甲', 'status': 'active'}])
        self.assertTrue(step(self.db, self.model([])))
        self.assertEqual(self.b.chat_job(second['jobId'])['status'], 'succeeded')

    def test_valid_alias_and_real_id_keep_their_own_targets(self):
        out = run_chat(self.db, self.req(), self.model(self.proposal('new')))
        self.assertTrue(out['approvalRequired'])
        approval, = self.b.pending_approvals()
        self.assertEqual(approval['changes'][1]['before']['title'], '旧事项甲')
        self.b.resolve_approval(approval['id'], True, approval['baseRevision'])
        self.assertEqual(self.b.rows('SELECT title,status FROM items ORDER BY rowid'),
                         [{'title': '旧事项甲', 'status': 'completed'},
                          {'title': '新事项乙', 'status': 'active'}])

    def test_pre_upgrade_saved_proposal_cannot_shadow_an_existing_id(self):
        out = run_chat(self.db, self.req(), self.model(self.proposal('safe')))
        # Recreate a previously persisted ambiguous proposal in the disposable fixture.
        self.b.c.execute('UPDATE chat_approvals SET proposal_json=? WHERE job_id=?',
                         (json.dumps(dict(commands=self.proposal(self.old), reason='旧版', reply='x')), out['jobId']))
        with self.assertRaises(Conflict):
            self.b.resolve_approval(out['jobId'], True, out['revision'])
        self.assertEqual(self.b.one('items', self.old)['status'], 'active')
        self.assertEqual(self.b.rows('SELECT title FROM items'), [{'title': '旧事项甲'}])
        self.b.resolve_approval(out['jobId'], False, out['revision'])
        self.assertFalse(self.b.pending_approvals())

    def test_generated_action_slot_cannot_overwrite_an_earlier_alias(self):
        commands = [
            {'type': 'createItem', 'as': 'a:0', 'payload': {'title': '新事项'}},
            {'type': 'decompose', 'as': 'a',
             'payload': {'itemId': self.old, 'actions': [{'title': '新行动'}]}},
        ]
        for batch in (commands, commands[::-1]):
            with self.subTest(first=batch[0]['type']):
                result = run_chat(self.db, self.req(), self.model(batch))
                self.assertEqual(result['committedCommandCount'], 0)
                self.assertFalse(self.b.rows('SELECT * FROM actions'))
                self.assertEqual(self.b.rows('SELECT title FROM items'), [{'title': '旧事项甲'}])
