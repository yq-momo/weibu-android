"""Real receipts behind the order, seven-day river and knowledge evidence."""
import datetime as dt
import unittest
from unittest.mock import patch

import test_gateway_rc1 as fixtures
import chat_queue
from growth import recorded_week
from gateway import GatewayBusiness, run_chat
from service import Conflict, uid
from test_rc5_progress_growth import Clock, RealDateTime


class RiverFacts(unittest.TestCase):
    def setUp(self):
        fixtures.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)

    state, req, model = fixtures.Tests.state, fixtures.Tests.req, fixtures.Tests.model

    def write(self, name, **data):
        return self.b.command(name, data, uid(), self.b.rev())

    def actions(self):
        item = self.write('createItem', title='街巷影集')['itemId']
        return self.write('decompose', itemId=item, actions=[
            {'title': t} for t in ('讨论', '选片', '备份原片', '题字', '试印', '装订')])['actionIds']

    def assign(self, *actions, base=True):
        return self.write('schedule', day=self.b.today(), actionIds=list(actions), baseline=base)['unitId']

    def test_proposal_remembers_members_in_order_without_unrelated_items(self):
        a, b, c, d, _, _ = self.actions()
        retired = self.assign(a)
        self.write('unschedule', unitId=retired)
        first, second = self.assign(c, b), self.assign(d)
        preview = self.b.approval_preview([
            dict(type='reorderPlan', payload=dict(day=self.b.today(), unitIds=[second, first], baselineCount=1)),
            dict(type='unschedule', payload=dict(unitId=first)),
        ])
        self.write('editAction', actionId=b, title='重新选片')
        units = preview[0]['before']['units']
        self.assertEqual([u['memberTitles'] for u in units], [['备份原片', '选片'], ['题字']])
        self.assertEqual(preview[1]['before']['memberTitles'], ['备份原片', '选片'])

    def test_reorder_keeps_locked_slots_after_return_and_requires_current_revision(self):
        a, b, c, d, e, f = self.actions()
        retired, partial, x, y = self.assign(a), self.assign(b, c), self.assign(d), self.assign(e)
        opt = self.assign(f, base=False)
        self.write('unschedule', unitId=retired)
        self.write('complete', actionId=c)
        day = self.b.today()
        revision = self.b.rev()
        payload = dict(day=day, unitIds=[partial, y, x, opt], baselineCount=3)
        with self.assertRaises(ValueError):
            self.write('reorderPlan', **{**payload, 'unitIds': [x, partial, y, opt]})
        self.assertEqual(self.b.rev(), revision)
        op = uid()
        first = self.b.command('reorderPlan', payload, op, revision)
        self.assertEqual(self.b.command('reorderPlan', payload, op, revision), {**first, 'duplicate': True})
        self.assertEqual(self.b.rev(), revision + 1)
        with self.assertRaises(Conflict):
            self.b.command('reorderPlan', payload, uid(), revision)
        self.assertEqual([(u['position'], u['id']) for u in self.b.live(day)],
                         [(2, partial), (3, y), (4, x), (5, opt)])
        self.assertEqual(self.state()['plans'][0]['baselineActionIds'], [b, c, e, d])
        self.write('complete', actionId=b)
        with self.assertRaises(ValueError):
            self.write('reorderPlan', **{**payload, 'baselineCount': 0})
        self.write('reorderPlan', **{**payload, 'unitIds': [partial, x, y, opt]})
        self.assertEqual(self.b.live(day)[0]['position'], 2)
        self.assertEqual(self.state()['preferences'], [])

    def test_earned_boats_are_real_units_and_later_reversal_removes_only_that_credit(self):
        clock = type('Day', (Clock,), {'instant': RealDateTime(2026, 2, 26, 12, tzinfo=dt.timezone.utc)})
        with patch('datetime.datetime', clock):
            a, b, c, *_ = self.actions()
            u = self.assign(b, a)
            self.write('complete', actionId=a)
            def history():
                return self.state()['growthDays'][0]
            self.assertEqual(history()['completedPlan'], [])
            clock.instant += dt.timedelta(minutes=17)
            self.write('complete', actionId=b)
            group = {'id': u, 'actionIds': [b, a], 'baseline': True, 'markedAt': '20:17'}
            self.assertEqual(history()['completedPlan'], [group])
            self.assertTrue(history()['goalMet'] and history()['allMet'])
            self.assign(c, base=False)
            self.assertTrue(history()['goalMet'])
            self.assertFalse(history()['allMet'])
            self.assertEqual(history()['completedPlan'], [group])
            clock.instant += dt.timedelta(days=1)
            self.assertEqual(history()['completedPlan'], [group])
            self.write('undoComplete', actionId=b)
            self.assertEqual(history()['completedPlan'], [])
            self.write('complete', actionId=b)
            self.assertEqual(history()['completedPlan'], [])
            clock.instant += dt.timedelta(days=6)
            self.assertNotIn('completedPlan', history())

    def test_goal_minute_uses_the_last_required_evidence_not_the_last_extra(self):
        clock = type('Day', (Clock,), {'instant': RealDateTime(2026, 2, 26, 0, 5, tzinfo=dt.timezone.utc)})
        with patch('datetime.datetime', clock):
            a, b, c, d, *_ = self.actions()
            first, second = self.assign(a, b), self.assign(c)
            other = self.assign(d, base=False)
            def today():
                return self.state()['growthDays'][-1]
            self.write('complete', actionId=b)
            clock.instant += dt.timedelta(minutes=12)
            self.write('complete', actionId=a)
            self.assertNotIn('goalAt', today())
            clock.instant += dt.timedelta(minutes=27)
            # Deliberately moving the goal can itself be the last fact.
            self.write('reorderPlan', day=self.b.today(), unitIds=[first, second, other], baselineCount=1)
            self.assertEqual(today()['goalAt'], '08:44')
            clock.instant += dt.timedelta(hours=3)
            self.write('reorderPlan', day=self.b.today(), unitIds=[first, other, second], baselineCount=1)
            self.write('complete', actionId=d)
            self.assertEqual(today()['goalAt'], '08:44')
            self.write('undoComplete', actionId=b)
            self.assertNotIn('goalAt', today())
            clock.instant += dt.timedelta(minutes=3)
            self.write('complete', actionId=b)
            self.assertEqual(today()['goalAt'], '11:47')
            self.write('complete', actionId=c)
            clock.instant += dt.timedelta(days=1)
            self.assertEqual(today()['goalAt'], '11:47')

    def test_older_week_is_bounded_revision_checked_and_receipt_based(self):
        clock = type('Day', (Clock,), {'instant': RealDateTime(2026, 2, 26, 14, 58, tzinfo=dt.timezone.utc)})
        with patch('datetime.datetime', clock):
            a, b, *_ = self.actions()
            day = self.b.today()
            self.assign(a)
            self.assign(b, base=False)
            self.write('complete', actionId=a)
            clock.instant += dt.timedelta(minutes=35)
            self.write('complete', actionId=b)
            clock.instant += dt.timedelta(days=11)
            self.assertNotIn('completedPlan',self.state()['growthDays'][0])
            rev = self.b.rev()
            def window(end):
                return recorded_week(self.b,end)
            for invalid in ('2026-02-29','20260226','2027-01-01'):
                with self.assertRaises(ValueError):
                    window(invalid)
            result = window('2026-03-04')
            self.assertEqual((result['today'],result['revision'],result['end']),
                             (self.b.today(),rev,'2026-03-04'))
            self.assertEqual([d['date'] for d in result['days']],[day])
            self.assertEqual(result['days'][0]['goalAt'],'22:58')
            entries = result['days'][0]['completedPlan']
            self.assertEqual([r['markedAt'] for r in entries],['22:58','23:33'])
            self.assertEqual(window('2026-03-05')['days'],[])
            self.assertEqual(self.b.rev(),rev)
            self.write('undoComplete', actionId=a)
            old = window(day)['days'][0]
            self.assertNotIn('goalAt',old)
            self.assertEqual(old['completedPlan'],[entries[1]])
            self.write('complete', actionId=a)
            self.assertNotIn('goalAt',window(day)['days'][0])

    def test_knowledge_uses_current_revision_and_explicit_confirmation_only(self):
        item = self.write('setKnowledge', content='上午选照片')['knowledgeId']
        self.write('setKnowledge', knowledgeId=item, content='晚上选照片')
        before = self.state()['preferences'][0]
        self.assertEqual(before['version'], 2)
        self.assertEqual(before['source'], 'user_stated')
        self.assertFalse(before['confirmed'])
        self.assertNotIn('上午选照片', str(before))
        proposal = run_chat(self.db, self.req(text='请记住这个偏好，测试原话不宜整段展示。'),
            self.model([{'type': 'setKnowledge', 'payload': {'content': '外出时带相机'}}],
                       reason='想沿途记录街景'))
        self.assertTrue(proposal['approvalRequired'])
        self.assertEqual(self.state()['preferences'], [before])
        self.b.resolve_approval(proposal['jobId'], True, proposal['revision'])
        new = next(p for p in self.state()['preferences'] if p['id'] != item)
        self.assertTrue(new['confirmed'])
        self.assertEqual(new['evidence'], '想沿途记录街景')
        self.assertNotIn('测试原话', str(new))
        self.assertNotIn('evidence', self.b.projection(include_history=False)['preferences'][0])
        self.write('retireKnowledge', knowledgeId=new['id'])
        self.assertEqual(self.state()['preferences'], [before])

    def test_chat_receipt_marks_only_changes_linked_to_the_successful_job(self):
        chat_queue.init_queue(self.db)
        def send(commands):
            item = chat_queue.submit(self.db, dict(text='讨论影集', refs=[], requestId=uid(),
                                                 context={'source':'business'}))
            chat_queue.step(self.db, self.model(commands, reply='我已为你记录。'))
            return item['jobId']
        def messages():
            return {r['jobId']:r for r in chat_queue.history(self.db)['messages']}
        saved = send([{'type':'createItem', 'payload':{'title':'街巷影集'}}])
        self.assertEqual(messages()[saved]['appliedKinds'], ['item'])
        empty = send([])
        self.assertEqual(messages()[empty]['status'], 'succeeded')
        self.assertNotIn('appliedKinds', messages()[empty])
        proposal = send([{'type':'setKnowledge', 'payload':{'content':'上午选片'}}])
        before = messages()[proposal]
        self.assertTrue(before['approval'])
        self.assertNotIn('appliedKinds', before)
        self.b.resolve_approval(proposal, True, self.b.rev())
        self.assertEqual(messages()[proposal]['appliedKinds'], ['knowledge'])
        self.assertEqual(messages()[saved]['appliedKinds'], ['item'])
        self.assertNotIn('appliedKinds', messages()[empty])
