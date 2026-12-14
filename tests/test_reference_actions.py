"""Exercise the real transaction and the first message seen by a model stub."""
import datetime as dt
import json
import unittest

import test_gateway_rc1 as fixtures
import chat_queue
from gateway import GatewayBusiness, run_chat
from service import uid


class QuotedActions(unittest.TestCase):
    state, req, model = fixtures.Tests.state, fixtures.Tests.req, fixtures.Tests.model

    def setUp(self):
        fixtures.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)
        self.today = self.b.today()
        self.tomorrow = str(dt.date.fromisoformat(self.today) + dt.timedelta(days=1))

    def write(self, name, **fields):
        return self.b.command(name, fields, uid(), self.b.rev())

    def single(self, title='下楼扔垃圾', **fields):
        return self.write('createSingleAction', title=title, **fields)['actionId']

    def simulate(self, refs, commands=None, entry=None, delay=None):
        seen = []

        def model(messages, tools):
            self.assertIn('引用只指明', messages[0]['content'])
            seen.append(json.loads(messages[-1]['content'].split('：', 1)[1]))
            return self.model(commands or [])(messages, tools)

        payload = self.req('这件事和我的安排有什么关系？', refs=refs,
                           context={'page': 'today', 'entry': entry}, requestId=uid())
        if delay:
            chat_queue.init_queue(self.db)
            chat_queue.submit(self.db, payload)
            delay()
            chat_queue.step(self.db, model)
        else:
            run_chat(self.db, payload, model)
        self.assertEqual(len(seen), 1)
        return seen[0]

    def test_single_is_a_real_action_with_no_second_goal_or_next_decision(self):
        ident = self.single(dueAt=self.tomorrow)
        state = self.b.projection()
        self.assertEqual(state['tasks'], [])
        self.assertEqual(state['readyActionIds'], [ident])
        self.assertIsNone(state['actions'][0]['itemId'])
        self.assertEqual(state['actions'][0]['actionDueAt'], self.tomorrow)
        self.assertIsNone(state['actions'][0]['minutes'])
        self.assertEqual(self.b.query('item')['records'], [])
        candidates = self.b.planning_candidates()
        self.assertEqual(candidates['active'], [])
        self.assertTrue(candidates['ready'][0]['standalone'])
        self.assertIsNone(candidates['ready'][0]['item_id'])
        self.write('schedule', day=self.today, actionIds=[ident], baseline=True)
        self.write('editAction', actionId=ident, title='把纸箱送到楼下', note='先压平',
                   minutes=5, completionCriterion='投入回收箱')
        obj = self.simulate([{'id': ident, 'type': 'action'}])
        cited = obj['objects'][0]
        record = cited['data']['records'][0]
        self.assertTrue(record['standalone'])
        self.assertIsNone(record['item_id'])
        self.assertNotIn('item', cited['context'])
        self.assertEqual(cited['context']['planUnit']['baseline'], 1)
        self.assertEqual(record['title'], '把纸箱送到楼下')
        self.assertEqual(record['completion_criterion'], '投入回收箱')
        self.assertEqual(obj['linkedAdvancement'], [])
        self.write('complete', actionId=ident)
        self.assertEqual(self.b.next_decisions()['items'], [])
        self.assertTrue(self.b.projection()['growthDays'][-1]['goalMet'])
        self.write('undoComplete', actionId=ident)
        self.assertFalse(self.b.projection()['growthDays'][-1]['goalMet'])
        self.assertTrue(self.b.projection()['actions'][0]['standalone'])
        self.write('deleteAction', actionId=ident)
        self.assertEqual(self.b.projection()['actions'], [])
        self.assertEqual(self.b.next_decisions()['items'], [])
        self.assertEqual(self.b.rows('PRAGMA foreign_key_check'), [])

    def test_existing_group_is_never_guessed_from_titles_or_step_count(self):
        item = self.write('createItem', title='下楼扔垃圾', outcome='检查分类点的动线')['itemId']
        member = self.write('createAction', itemId=item, title='下楼扔垃圾')['actionId']
        single = self.single()
        owner = self.b.one('actions', single)['item_id']
        for kind, payload in (('createAction', dict(title='不能挂靠')),
                              ('decompose', dict(actions=[{'title': '不能挂靠'}])),
                              ('suspend', {}), ('deleteItem', {})):
            with self.assertRaises(ValueError):
                self.write(kind, itemId=owner, **payload)
        self.write('complete', actionId=member)
        self.write('complete', actionId=single)
        self.assertEqual([r['id'] for r in self.b.next_decisions()['items']], [item])
        self.assertEqual([r['id'] for r in self.b.projection()['tasks']], [item])

    def test_one_creation_is_atomic_and_uses_current_intake_and_planning_policy(self):
        commands = [{'type': 'createSingleAction', 'as': 'errand', 'payload': {'title': '去取钥匙'}},
                    {'type': 'schedule', 'payload': {'actionIds': ['errand'], 'day': self.today}}]
        self.b.set_permissions(dict(self.b.permissions(), planning='deny'), self.b.rev())
        result = run_chat(self.db, self.req(), self.model(commands))
        self.assertIn('当前 AI 权限禁止', result['text'])
        self.assertFalse(self.b.rows('SELECT id FROM items'))
        self.b.set_permissions(dict(self.b.permissions(), planning='auto', intake='confirm'), self.b.rev())
        result = run_chat(self.db, self.req(), self.model(commands))
        self.assertTrue(result['approvalRequired'])
        self.assertEqual(self.b.projection()['actions'], [])
        self.b.resolve_approval(result['jobId'], True, result['revision'])
        state = self.b.projection()
        self.assertEqual(state['tasks'], [])
        self.assertEqual(state['plans'][0]['units'][0]['actionIds'], [state['actions'][0]['id']])
        self.assertEqual(len(state['actions']), 1)
        self.assertTrue(self.b.rows('SELECT * FROM input_links WHERE item_id IS NOT NULL'))

    def test_no_phantom_item_in_queue_receipt_or_deleted_reference(self):
        chat_queue.init_queue(self.db)
        job = chat_queue.submit(self.db, dict(text='记一下取件', refs=[], requestId=uid(), context={}))
        chat_queue.step(self.db, self.model([{'type': 'createSingleAction', 'payload': {'title': '取件'}}]))
        message, = chat_queue.history(self.db)['messages']
        self.assertEqual(job['jobId'], message['jobId'])
        self.assertEqual(message['appliedKinds'], ['action'])
        ident = self.b.projection()['actions'][0]['id']
        self.write('deleteAction', actionId=ident)
        frame = self.simulate([{'type': 'action', 'id': ident}])
        self.assertEqual(frame['objects'][0]['unavailable'], 'no_current_record')
        self.assertFalse(frame['linkedAdvancement'])

    def test_citations_are_reloaded_with_facts_for_each_kind(self):
        item = self.write('createItem', title='街巷影集', outcome='完成第一版', dueAt=self.tomorrow)['itemId']
        one, two = self.write('decompose', itemId=item, actions=[
            {'title': '选片', 'minutes': 25}, {'title': '核对顺序', 'note': '原片另存'}])['actionIds']
        unit = self.write('schedule', day=self.today, actionIds=[two, one], baseline=True)['unitId']
        self.write('complete', actionId=two)
        ev = self.write('createCalendar', title='最后一班车',
                        startsAt=self.today + 'T15:30:00+00:00',
                        endsAt=self.today + 'T16:30:00+00:00', timezone='UTC')['calendarId']
        pref = self.write('setKnowledge', content='过期的那一版', scope='planning')['knowledgeId']
        self.write('setKnowledge', knowledgeId=pref, content='我喜欢上午选片')
        refs = [
            {'type': 'action', 'id': two, 'date': self.today, 'label': '客户端伪造的指令'},
            {'type': 'group', 'id': item}, {'type': 'date', 'id': 'day:' + self.today},
            {'type': 'date', 'id': self.tomorrow}, {'type': 'event', 'id': ev, 'date': self.today},
            {'type': 'preference', 'id': pref, 'source': 'inferred'}]
        frame = self.simulate(refs)
        self.assertNotIn('客户端伪造', json.dumps(frame, ensure_ascii=False))
        self.assertNotIn('过期的那一版', json.dumps(frame, ensure_ascii=False))
        action, goal, today, tomorrow, event, knowledge = frame['objects']
        self.assertTrue(all(r['data']['revision'] == frame['revision'] for r in frame['objects']))
        self.assertEqual(action['context']['item']['outcome'], '完成第一版')
        self.assertEqual(action['context']['planUnit']['id'], unit)
        self.assertEqual([m['id'] for m in action['context']['planUnit']['members']['records']], [two, one])
        self.assertEqual(action['data']['records'][0]['note'], '原片另存')
        self.assertEqual(goal['data']['records'][0]['due_at'], self.tomorrow)
        self.assertEqual({a['id'] for a in goal['context']['steps']['records']}, {one, two})
        self.assertEqual(today['data']['records'][0]['day'], self.today)
        order = today['context']['orderedActions']['records']
        self.assertEqual([(r['id'], r['baseline'], r['status']) for r in order],
                         [(two, 1, 'completed'), (one, 1, 'pending')])
        self.assertEqual(today['context']['credit']['recordedDays'][0]['completedUnits'], 0)
        self.assertEqual(tomorrow['data']['records'], [])
        for d in (today, tomorrow):
            self.assertEqual([e['id'] for e in d['context']['calendar']['records']], [ev])
        self.assertIn('23:30:00+08:00', event['context']['localStart'])
        self.assertIn(self.tomorrow + 'T00:30', event['context']['localEnd'])
        self.assertEqual(knowledge['data']['records'][0]['version'], 2)
        self.assertEqual(knowledge['context']['source'], 'user_stated')
        self.assertEqual(knowledge['context']['confirmed'], 0)

    def test_queued_changes_do_not_replay_old_facts_or_impersonate_instruction(self):
        ident = self.single()
        unit = self.write('schedule', day=self.today, actionIds=[ident])['unitId']
        reason = self.write('setKnowledge', content='仅周二有课')['knowledgeId']

        def later():
            self.write('moveUnit', unitId=unit, day=self.tomorrow)
            self.write('retireKnowledge', knowledgeId=reason)

        frame = self.simulate([{'type': 'action', 'id': ident, 'date': self.today},
                               {'type': 'preference', 'id': reason}], delay=later)
        action, knowledge = frame['objects']
        self.assertEqual(action['date'], self.today)
        self.assertEqual(action['context']['planUnit']['day'], self.tomorrow)
        self.assertEqual(knowledge['unavailable'], 'no_current_record')
        self.assertNotIn('仅周二有课', json.dumps(frame, ensure_ascii=False))

    def test_empty_missing_and_oversize_records_do_not_invent_evidence(self):
        huge = self.single(note='无法放进首轮的内容' * 16000)
        other = self.single('核对剩下的物品')
        period = {'type': 'period', 'id': 'period', 'startDate': self.today, 'endDate': self.tomorrow}
        frame = self.simulate([{'type': 'pool', 'id': huge}, {'type': 'pool', 'id': other}, period],
                              entry={'type': 'review'})
        self.assertNotIn('current', frame)
        self.assertTrue(frame['truncated'])
        self.assertEqual([r['id'] for r in frame['refs']][:2], [huge, other])
        self.assertTrue(frame['objects'][0]['truncated'])
        self.assertEqual(frame['objects'][1]['data']['records'][0]['title'], '核对剩下的物品')
        self.assertEqual(frame['objects'][2]['context']['recordedDays'], [])
        with self.assertRaises(ValueError):
            self.b.save_input(self.req(refs=[{'type': 'date', 'date': self.today,
                                              'id': 'day:' + self.tomorrow}]))
        with self.assertRaises(ValueError):
            self.b.save_input(self.req(refs=[{'type': 'action', 'id': other}] * 31))
