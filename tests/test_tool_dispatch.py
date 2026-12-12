"""Keep the advertised ordinary model tools connected to real handlers."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'modules')]

from gateway import GatewayBusiness, execute_claimed_chat, init_db


def function_call(name, arguments, call_id):
    return {
        'id': call_id,
        'type': 'function',
        'function': {
            'name': name,
            'arguments': json.dumps(arguments, ensure_ascii=False),
        },
    }


class ToolDispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'tool-dispatch.sqlite'
        shutil.copy(ROOT / 'weibu-v0.10.sqlite', self.db)
        init_db(self.db)
        self.business = GatewayBusiness(self.db)
        self.addCleanup(self.business.c.close)

    def test_every_advertised_read_tool_reaches_its_handler(self):
        item = self.business.command(
            'createItem', {'title': '合成工具路由事项'},
            'tool-dispatch-fixture', self.business.rev(),
        )
        saved, _, _ = self.business.save_input({
            'text': '验证公开工具路由',
            'expectedRevision': self.business.rev(),
            'requestId': 'tool-dispatch-request',
            'refs': [],
            'context': {'source': 'business'},
        })
        job = self.business.claim(saved['jobId'], seconds=900)

        cases = {
            'get_context': ({'scene': 'plan'}, 'context'),
            'query_objects': ({'kind': 'item', 'id': item['itemId']}, 'query'),
            'review': ({'mode': 'period', 'days': 1}, 'review'),
            'trace': ({'kind': 'input', 'id': saved['inputId']}, 'trace'),
        }
        calls = [
            function_call(name, arguments, f'call-{call_id}')
            for name, (arguments, call_id) in cases.items()
        ]
        expected_ids = {call['id'] for call in calls}
        provider_calls = 0

        def fake_provider(messages, tools):
            nonlocal provider_calls
            names = {tool['function']['name'] for tool in tools}
            self.assertEqual(names, set(cases) | {'apply_changes'})
            provider_calls += 1
            if provider_calls == 1:
                return {'content': None, 'tool_calls': calls}

            self.assertEqual(provider_calls, 2)
            replies = {
                message['tool_call_id']: json.loads(message['content'])
                for message in messages
                if message.get('role') == 'tool'
            }
            self.assertEqual(set(replies), expected_ids)

            context = replies['call-context']
            self.assertEqual(context['scene'], 'plan')
            self.assertIn('planningFacts', context)

            query = replies['call-query']
            self.assertEqual(query['records'][0]['id'], item['itemId'])
            self.assertEqual(query['records'][0]['title'], '合成工具路由事项')

            review = replies['call-review']
            self.assertEqual(review['mode'], 'period')
            self.assertIn('coverage', review)

            trace = replies['call-trace']
            self.assertEqual(trace['mode'], 'event')
            self.assertEqual(trace['scope'], {
                'kind': 'input', 'id': saved['inputId'],
            })
            self.assertEqual(
                trace['facts']['selected_current_or_historical_record']['id'],
                saved['inputId'],
            )
            return {
                'content': None,
                'tool_calls': [function_call('apply_changes', {
                    'commands': [],
                    'reason': '工具读取已验证',
                    'reply': '合成工具路由验证完成',
                }, 'call-submit')],
            }

        before = self.business.rev()
        result = execute_claimed_chat(self.business, job, fake_provider, self.db)

        self.assertEqual(provider_calls, 2)
        self.assertTrue(result['persisted'])
        self.assertEqual(result['jobId'], saved['jobId'])
        self.assertEqual(result['jobStatus'], 'succeeded')
        self.assertEqual(result['committedCommandCount'], 0)
        self.assertEqual(self.business.rev(), before + 1)
        self.assertEqual(result['revision'], self.business.rev())
        self.assertEqual(self.business.chat_job(saved['jobId'])['status'], 'succeeded')


if __name__ == '__main__':
    unittest.main()
