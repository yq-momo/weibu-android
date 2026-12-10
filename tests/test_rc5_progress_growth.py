"""Independent RC5: real commits on temporary copies, frozen civil time, no paid model."""
import datetime as dt, unittest, json
from unittest.mock import patch
import test_gateway_rc1 as base
from gateway import GatewayBusiness,run_chat
from service import uid
from growth import evaluate

RealDateTime=dt.datetime
class Clock(RealDateTime):
    instant=RealDateTime(2026,12,9,2,tzinfo=dt.timezone.utc)
    @classmethod
    def now(cls,tz=None):
        return cls.instant.astimezone(tz) if tz else cls.instant.replace(tzinfo=None)

class RC5(unittest.TestCase):
    setUp=base.Tests.setUp;tearDown=base.Tests.tearDown;state=base.Tests.state;req=base.Tests.req;model=base.Tests.model
    def cmd(self,b,k,p):return b.command(k,p,uid(),b.rev())
    def item(self,b,title='结构化学',scope='结构化学'):
        return self.cmd(b,'createItem',{'title':title,'methodScope':scope})['itemId']
    def actions(self,b,i,*titles):return self.cmd(b,'decompose',{'itemId':i,'actions':[{'title':t} for t in titles]})['actionIds']
    def test_progress_detected_not_automatic(self):
        b=GatewayBusiness(self.db)
        try:
            i=self.item(b);a,c=self.actions(b,i,'试做','订正')
            self.assertEqual(b.next_decisions()['items'],[])
            self.cmd(b,'complete',{'actionId':a});self.assertEqual(b.next_decisions()['items'],[])
            self.cmd(b,'complete',{'actionId':c});self.assertEqual(b.next_decisions()['items'][0]['status'],'needs_decision');self.assertEqual(b.one('items',i)['status'],'active');self.assertEqual(b.c.execute('SELECT COUNT(*) FROM ai_jobs').fetchone()[0],0)
            self.cmd(b,'undoComplete',{'actionId':c});self.assertEqual(b.next_decisions()['items'],[])
            self.cmd(b,'complete',{'actionId':c});self.assertEqual(len(b.next_decisions()['items']),1)
            self.cmd(b,'suspend',{'itemId':i});self.assertEqual(b.next_decisions()['items'],[])
        finally:b.c.close()
    def test_wait_persists_and_method_use_trace(self):
        b=GatewayBusiness(self.db)
        try:
            i=self.item(b);a=self.actions(b,i,'试做')[0];self.cmd(b,'complete',{'actionId':a});method=self.cmd(b,'setMethod',{'scope':'结构化学','key':'学习','content':'先作业'})
            wait={'type':'waitForFeedback','payload':{'itemId':i,'question':'有多少题不会？'}}
            run_chat(self.db,self.req('继续这个事项',refs=[{'type':'item','id':i}]),self.model([wait]));self.assertEqual(b.next_decisions()['items'][0]['status'],'waiting_feedback')
            # Unrelated revision and repeated wait do not create new waiting records.
            self.cmd(b,'setTargetIntensity',{'intensity':'relaxed'});run_chat(self.db,self.req('还没反馈'),self.model([wait]));self.assertEqual(b.c.execute('SELECT COUNT(*) FROM item_waits').fetchone()[0],1)
            p={'type':'decompose','payload':{'itemId':i,'actions':[{'title':'补薄弱点'}],'methodRefs':[{'id':method['knowledgeId'],'version':method['version']}]}}
            seen=[]
            def model(msgs,tools):
                data=json.loads(msgs[-1]['content'].split('：',1)[1]);seen.extend(data['linkedAdvancement']);return self.model([p])(msgs,tools)
            run_chat(self.db,self.req('只有两题不会',refs=[{'type':'item','id':i}]),model);self.assertTrue(seen[0]['waitingFeedback']);self.assertEqual(b.next_decisions()['items'],[]);self.assertEqual(b.c.execute('SELECT COUNT(*) FROM decision_method_uses').fetchone()[0],1)
            ctx=b.advancement_context(i);self.assertTrue(any(x['reportedMethodUses'] for x in ctx['recentDecisions']))
            with self.assertRaises(ValueError):run_chat(self.db,self.req('重复生成'),self.model([p]))
            self.assertEqual(len(b.rows('SELECT id FROM actions WHERE item_id=?',(i,))),2)
        finally:b.c.close()
    def test_unrelated_method_rejected(self):
        b=GatewayBusiness(self.db)
        try:
            i=self.item(b,'英语','英语');m=self.cmd(b,'setMethod',{'scope':'结构化学','key':'学习','content':'先作业'})
            with self.assertRaises(ValueError):run_chat(self.db,self.req('复习英语'),self.model([{'type':'decompose','payload':{'itemId':i,'actions':[{'title':'复习'}],'methodRefs':[{'id':m['knowledgeId'],'version':m['version']}]}}]))
            self.assertEqual(b.rows('SELECT id FROM actions'),[])
        finally:b.c.close()
    def test_pending_priority_after_fifty_history(self):
        b=GatewayBusiness(self.db)
        try:
            i=self.item(b)
            for n in range(51):
                a=self.actions(b,i,f'历史{n}')[0];self.cmd(b,'complete',{'actionId':a})
            pending=self.actions(b,i,'目前待做')[0];ctx=b.advancement_context(i)
            self.assertEqual(ctx['actions'][0]['id'],pending);self.assertTrue(ctx['truncated']['actions']);self.assertEqual(len(ctx['recentExecution']),20)
        finally:b.c.close()
    def test_growth_midnight_reversal_overdue_and_restart(self):
        with patch('datetime.datetime',Clock):
            Clock.instant=RealDateTime(2026,12,9,2,tzinfo=dt.timezone.utc)
            b=GatewayBusiness(self.db)
            try:
                d=b.today();i=self.item(b);a,c,e=self.actions(b,i,'完整','部分一','部分二');self.cmd(b,'schedule',{'day':d,'actionIds':[a],'baseline':True});u=self.cmd(b,'schedule',{'day':d,'actionIds':[c,e]})['unitId'];self.cmd(b,'complete',{'actionId':a});self.cmd(b,'complete',{'actionId':c})
                self.assertEqual(b.projection()['growthDays'][0]['completedUnits'],1)
                Clock.instant+=dt.timedelta(days=1)
                s=b.projection();past=next(x for x in s['growthDays'] if x['date']==d);self.assertEqual((past['plannedUnits'],past['completedUnits'],past['goalMet'],past['settled']),(2,1,True,True));self.assertEqual([x['id'] for x in s['overdueActions']],[e]);self.assertTrue(s['growthCoverage']['complete'])
                self.cmd(b,'moveUnit',{'unitId':u,'day':b.today()});self.cmd(b,'complete',{'actionId':e});s=b.projection();past=next(x for x in s['growthDays'] if x['date']==d);self.assertEqual((past['plannedUnits'],past['completedUnits']),(2,1));self.assertEqual(s['overdueActions'],[])
                self.assertEqual(len({x['id'] for x in s['achievements']}),len(s['achievements']))
                self.cmd(b,'undoComplete',{'actionId':a});s=b.projection();past=next(x for x in s['growthDays'] if x['date']==d);self.assertEqual(past['completedUnits'],0)
                b.c.close();b=GatewayBusiness(self.db);self.assertEqual(b.projection()['growthDays'],s['growthDays']);self.assertEqual(b.projection()['achievements'],s['achievements'])
            finally:b.c.close()
    def test_achievement_thresholds_and_gap(self):
        start=dt.date(2026,1,1)
        def row(n,a,p=1):return dict(date=str(start+dt.timedelta(days=n)),plannedUnits=p,completedUnits=a,goalMet=a>0,allMet=a==p,settled=True)
        rs=[row(n,1) for n in range(7)]+[row(7,0),row(8,0),row(9,1)]
        awards=evaluate(rs,'2026-02-01');ids={x['id'] for x in awards};self.assertIn('bloom:r30:streak',ids);self.assertIn('restart:r30:1',ids);self.assertIn('baseline:r30:1',ids);self.assertEqual(len(ids),len(awards));self.assertNotIn('restart:r30:1',{x['id'] for x in evaluate([r for r in rs if r['date']!=str(start+dt.timedelta(days=8))],'2026-02-01')})
    def test_finish_needs_confirmation_and_undo_reopens(self):
        b=GatewayBusiness(self.db)
        try:
            i=self.item(b);a=self.actions(b,i,'提交')[0];self.cmd(b,'complete',{'actionId':a});cmd={'type':'finishItem','payload':{'itemId':i}}
            out=run_chat(self.db,self.req('确认提交已经完成'),self.model([cmd]));self.assertTrue(out['approvalRequired']);self.assertEqual(b.one('items',i)['status'],'active');b.resolve_approval(out['jobId'],True,out['revision']);self.assertEqual(b.one('items',i)['status'],'completed');self.assertEqual(b.next_decisions()['items'],[])
            self.cmd(b,'undoComplete',{'actionId':a});self.assertEqual(b.one('items',i)['status'],'active');self.assertEqual(b.one('actions',a)['status'],'pending');self.assertEqual(b.next_decisions()['items'],[])
        finally:b.c.close()
    def test_ai_cannot_exceed_explicit_capacity(self):
        b=GatewayBusiness(self.db)
        try:
            i=self.item(b);a=self.cmd(b,'decompose',{'itemId':i,'actions':[{'title':'两小时','minutes':120}]})['actionIds'][0];day=b.today()
            # Set existing supported capacity field through trusted fixture transaction.
            with b.operation('user','fixtureCapacity',uid()),b.tx():
                b.c.execute("INSERT INTO day_plans(day,capacity_minutes,precision,updated_at) VALUES(?,60,'detailed',?)",(day,dt.datetime.now(dt.timezone.utc).isoformat()));b.c.execute('UPDATE app_state SET revision=revision+1 WHERE id=1')
            cmd={'type':'schedule','payload':{'day':day,'actionIds':[a]}}
            with self.assertRaises(ValueError):run_chat(self.db,self.req('规划'),self.model([cmd]))
            self.assertEqual(b.rows('SELECT id FROM plan_units'),[])
            self.cmd(b,'schedule',cmd['payload']);self.assertEqual(len(b.rows('SELECT id FROM plan_units')),1)
        finally:b.c.close()
    def test_user_can_reopen_completed_item_without_action(self):
        b=GatewayBusiness(self.db)
        try:
            i=self.item(b);o=run_chat(self.db,self.req('事项已经达成'),self.model([{'type':'finishItem','payload':{'itemId':i}}]));b.resolve_approval(o['jobId'],True,o['revision']);self.assertEqual(b.one('items',i)['status'],'completed')
            o=run_chat(self.db,self.req('重新开始'),self.model([{'type':'reopenItem','payload':{'itemId':i}}]));self.assertTrue(o['approvalRequired']);b.resolve_approval(o['jobId'],True,o['revision']);self.assertEqual(b.next_decisions()['items'][0]['id'],i)
        finally:b.c.close()
