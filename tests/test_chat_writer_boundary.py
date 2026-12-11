"""A leased chat job can finish only through the gateway's approval policy."""
import unittest

import test_gateway_rc1 as base
from gateway import GatewayBusiness


class ChatWriterBoundary(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)
        self.b.set_permissions({**self.b.permissions(), 'intake': 'deny'}, self.b.rev())

    def test_legacy_writers_reject_chat_even_with_a_valid_lease(self):
        for writer in ('apply_capture', 'apply_action_job'):
            with self.subTest(writer=writer):
                request, _, _ = self.b.save_input({'text': '普通聊天', 'expectedRevision': self.b.rev()})
                job = self.b.claim(request['jobId'])
                before = self.b.rev()
                with self.assertRaisesRegex(ValueError, 'chat'):
                    if writer == 'apply_capture':
                        self.b.apply_capture(job['id'], job['lease_token'], {'items': [{'title': '越过策略'}]})
                    else:
                        self.b.apply_action_job(job['id'], job['lease_token'],
                            [{'type': 'createItem', 'payload': {'title': '越过策略'}}], '合成测试')
                self.assertEqual(self.b.rev(), before)
                self.assertFalse(self.b.rows('SELECT * FROM items'))
                self.assertEqual(self.b.chat_job(job['id'])['status'], 'running')
                # Rejecting a wrong writer does not consume the valid job.
                result = self.b.commit_proposal(job, {
                    'commands': [{'type': 'createItem', 'payload': {'title': '受策略约束'}}],
                    'reason': '合成测试', 'reply': '处理完成',
                })
                self.assertIn('当前 AI 权限禁止', result['text'])
                self.assertFalse(self.b.rows('SELECT * FROM items'))

    def test_stored_scene_constrains_a_caller_that_omits_read_only(self):
        self.b.set_permissions({**self.b.permissions(), 'intake': 'auto'}, self.b.rev())
        for scene in ('review', 'collaborationReflection'):
            with self.subTest(scene=scene):
                request, _, _ = self.b.save_input({
                    'text': '只读', 'expectedRevision': self.b.rev(), 'context': {'entry': {'type': scene}}
                })
                job = self.b.claim(request['jobId'])
                before = self.b.rev()
                with self.assertRaisesRegex(ValueError, 'write not authorized'):
                    self.b.commit_proposal(job, {
                        'commands': [{'type': 'createItem', 'payload': {'title': '禁止写入'}}],
                        'reason': '合成测试', 'reply': '已创建',
                    })
                self.assertEqual(self.b.rev(), before)
                self.assertFalse(self.b.rows('SELECT * FROM items'))
                self.assertEqual(self.b.chat_job(job['id'])['status'], 'running')
                self.b.commit_proposal(job, {'commands': [], 'reason': '只读', 'reply': '已复盘'})

    def test_non_chat_capture_still_uses_its_original_contract(self):
        self.b.set_permissions({**self.b.permissions(), 'intake': 'auto'}, self.b.rev())
        request = self.b.command('capture', {'text': '传统录入'}, 'capture', self.b.rev())
        job = self.b.claim(request['jobId'])
        result = self.b.apply_capture(job['id'], job['lease_token'], {'items': [{'title': '旧链路'}]})
        self.assertEqual(result['status'], 'succeeded')
        self.assertEqual(self.b.rows('SELECT title FROM items'), [{'title': '旧链路'}])
