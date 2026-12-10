"""Independent RC3 regression: scoped feedback and former calendar states."""
import unittest,datetime as dt,json
import test_gateway_rc1 as base
from gateway import GatewayBusiness,run_chat
from review import Review
from service import uid

class RC3(unittest.TestCase):
 setUp=base.Tests.setUp;tearDown=base.Tests.tearDown;state=base.Tests.state;req=base.Tests.req;model=base.Tests.model
 def cmd(self,b,k,p):return b.command(k,p,uid(),b.rev())
 def test_moved_calendar_is_recalled_by_original_business_date(self):
  b=GatewayBusiness(self.db)
  try:
   d=dt.date.fromisoformat(b.today())+dt.timedelta(days=2);later=d+dt.timedelta(days=10)
   def ts(x,h):return f'{x}T{h}:00:00+08:00'
   i=self.cmd(b,'createCalendar',{'title':'原定课程','startsAt':ts(d,'09'),'endsAt':ts(d,'10'),'timezone':'Asia/Shanghai'})['calendarId']
   rev=b.rev();self.cmd(b,'editCalendar',{'calendarId':i,'startsAt':ts(later,'09'),'endsAt':ts(later,'10')});self.cmd(b,'cancelCalendar',{'calendarId':i})
   r=Review(self.db)
   try:
    out=r.period(str(d),str(d));self.assertEqual(out['facts']['calendar_current'],[])
    h=out['facts']['calendar_former_states'];self.assertEqual(len(h),1);self.assertEqual(h[0]['id'],i);self.assertEqual(h[0]['state_before_revision'],rev+1);self.assertEqual(h[0]['record']['starts_at'],ts(d,'09'));self.assertNotEqual(h[0]['record']['status'],'cancelled');self.assertTrue(h[0]['change_ids']);self.assertTrue(any(e['kind']=='change' and e['id'] in h[0]['change_ids'] for e in out['events']))
    self.assertEqual(r.period(str(d-dt.timedelta(days=1)),str(d-dt.timedelta(days=1)))['facts']['calendar_former_states'],[])
    # Cancellation is a former state, not evidence of attendance.
    self.assertTrue(any(x['id']==i for x in r.period(str(later),str(later))['facts']['calendar_former_states']))
   finally:r.c.close()
  finally:b.c.close()
 def test_same_transaction_multiple_updates_not_fake_history(self):
  b=GatewayBusiness(self.db)
  try:
   d=dt.date.fromisoformat(b.today())+dt.timedelta(days=3)
   def interval(x):return {'startsAt':f'{x}T09:00:00+08:00','endsAt':f'{x}T10:00:00+08:00'}
   i=self.cmd(b,'createCalendar',{'title':'课','timezone':'Asia/Shanghai',**interval(d)})['calendarId']
   commands=[{'type':'editCalendar','payload':{'calendarId':i,**interval(d+dt.timedelta(days=n))}} for n in (1,2)]
   o=run_chat(self.db,self.req('移动课程两次'),self.model(commands));b.resolve_approval(o['jobId'],True,o['revision']);r=Review(self.db)
   try:
    self.assertEqual(r.period(str(d+dt.timedelta(days=1)),str(d+dt.timedelta(days=1)))['facts']['calendar_former_states'],[])
    self.assertEqual(len(r.period(str(d),str(d))['facts']['calendar_former_states']),1)
   finally:r.c.close()
  finally:b.c.close()
 def test_feedback_next_conversation_and_unrelated_scope(self):
  method='先做章节作业，逐题弄懂，再看网课，最后让 AI 出题'
  def capture(text,conversation,refs=[]):
   seen=[]
   def m(msgs,tools):
    data=json.loads(msgs[-1]['content'].split('：',1)[1]);seen.extend(data['applicableMethodCandidates']['groups']);return self.model([])(msgs,tools)
   run_chat(self.db,self.req(text,conversationId=conversation,refs=refs),m);return seen
  self.assertEqual(capture('复习结构化学第三章','before'),[])
  o=run_chat(self.db,self.req(method,conversationId='feedback'),self.model([{'type':'setMethod','payload':{'scope':'结构化学','key':'学习方法','content':method}}]));self.assertTrue(o['approvalRequired'])
  self.assertEqual(capture('复习结构化学第五章','before-approval'),[])
  # A new chat changes revision, so old approval correctly expires. Reject and re-propose.
  b=GatewayBusiness(self.db)
  try:b.resolve_approval(o['jobId'],False,b.rev())
  finally:b.c.close()
  o=run_chat(self.db,self.req(method,conversationId='feedback2'),self.model([{'type':'setMethod','payload':{'scope':'结构化学','key':'学习方法','content':method}}]));b=GatewayBusiness(self.db)
  try:b.resolve_approval(o['jobId'],True,o['revision']);i=self.cmd(b,'createItem',{'title':'第五章','methodScope':'结构化学'})['itemId']
  finally:b.c.close()
  match=capture('复习结构化学第五章','new-chat');self.assertEqual(match[0]['methods'][0]['content'],method);self.assertEqual(match[0]['match'],'literal_input')
  self.assertEqual(capture('复习化学专业英语','english'),[])
  self.assertEqual(capture('继续这个事项','linked',refs=[{'type':'item','id':i}])[0]['match'],'linked_item')
 def test_global_and_scope_deduplicated_and_current_only(self):
  b=GatewayBusiness(self.db)
  try:
   for scope,content in [('all','通用原则'),('结构化学','学科方法'),('专业英语','英语方法')]:self.cmd(b,'setMethod',{'scope':scope,'key':'学习','content':content})
   groups=b.relevant_methods('结构化学第五章',[])['groups'];self.assertEqual([g['scope'] for g in groups],['all','结构化学']);self.assertEqual(sum(len(g['methods']) for g in groups),2)
   self.cmd(b,'setMethod',{'scope':'结构化学','key':'学习','content':'更新后方法'});self.assertEqual(b.relevant_methods('结构化学',[])['groups'][1]['methods'][0]['content'],'更新后方法')
  finally:b.c.close()
 def test_planning_facts_overlapping_calendar_and_unknown_estimates(self):
  b=GatewayBusiness(self.db)
  try:
   d=b.today();nxt=str(dt.date.fromisoformat(d)+dt.timedelta(days=1))
   def event(title,start,end):return self.cmd(b,'createCalendar',{'title':title,'startsAt':start,'endsAt':end,'timezone':'Asia/Shanghai'})['calendarId']
   event('跨日',f'{d}T23:00:00+08:00',f'{nxt}T01:00:00+08:00');event('重叠',f'{d}T22:30:00+08:00',f'{d}T23:30:00+08:00');cancel=event('取消',f'{d}T18:00:00+08:00',f'{d}T19:00:00+08:00');self.cmd(b,'cancelCalendar',{'calendarId':cancel})
   i=self.cmd(b,'createItem',{'title':'任务'})['itemId'];a=self.cmd(b,'decompose',{'itemId':i,'actions':[{'title':'已知','minutes':120},{'title':'未知'}]})['actionIds'];self.cmd(b,'schedule',{'day':d,'actionIds':a})
   f=b.context_for('plan')['planningFacts'];self.assertEqual(len(f['calendarEvents']),2);self.assertEqual(f['dailyFacts'][0]['calendarConfirmedMinutes'],90);self.assertEqual(f['dailyFacts'][1]['calendarConfirmedMinutes'],60);self.assertEqual(f['dailyFacts'][0]['plannedKnownMinutes'],120);self.assertEqual(f['dailyFacts'][0]['plannedUnknownCount'],1);self.assertIsNone(f['dailyFacts'][0]['knownExceedsConfiguredCapacity']);self.assertTrue(all('timezone' in e and 'starts_at' in e for e in f['calendarEvents']))
  finally:b.c.close()
