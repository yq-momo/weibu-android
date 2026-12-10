"""Independent security regressions: synthetic data, no model API, no original DB writes."""
import sys, unittest, threading, urllib.request, urllib.error, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_gateway_rc1 as base
from gateway import GatewayBusiness, run_chat
from service import Conflict
from server import make_server

class ApprovalTests(unittest.TestCase):
 setUp=base.Tests.setUp;tearDown=base.Tests.tearDown;state=base.Tests.state;req=base.Tests.req;model=base.Tests.model
 def stage(self,commands,text='不要改数据'):
  o=run_chat(self.db,self.req(text),self.model(commands));self.assertTrue(o['approvalRequired']);return o
 def cal(self,b,title='虚构日程'):
  return {'title':title,'startsAt':b.today()+'T12:00:00+08:00','endsAt':b.today()+'T13:00:00+08:00','timezone':'Asia/Shanghai'}
 def test_method_overwrite_blocked_then_rejected(self):
  b=GatewayBusiness(self.db)
  try:
   k=b.command('setMethod',{'scope':'化学','key':'学习','content':'先做作业'},'u',b.rev())['knowledgeId'];o=self.stage([{'type':'setMethod','payload':{'scope':'化学','key':'学习','content':'先看课'}}]);self.assertEqual(b.one('personal_knowledge',k)['content'],'先做作业');self.assertEqual(b.pending_approvals()[0]['changes'][0]['before']['content'],'先做作业');self.assertEqual(b.one('personal_knowledge',k)['version'],1);b.resolve_approval(o['jobId'],False,o['revision']);self.assertEqual(b.pending_approvals(),[]);self.assertEqual(b.one('personal_knowledge',k)['version'],1)
   with self.assertRaises(Conflict):b.resolve_approval(o['jobId'],True,o['revision'])
  finally:b.c.close()
 def test_forged_calendar_and_mixed_batch(self):
  b=GatewayBusiness(self.db)
  try:
   o=self.stage([{'type':'createItem','payload':{'title':'测试事项'}},{'type':'createCalendar','payload':{**self.cal(b),'source':'user_stated'}}]);self.assertEqual(b.rows('select * from calendar_events'),[]);self.assertEqual(b.rows('select * from items'),[])
   with self.assertRaises(Conflict):b.claim(o['jobId'])
   b.c.close();b=GatewayBusiness(self.db);a=b.pending_approvals()[0];self.assertEqual(len(a['changes']),2);self.assertFalse(a['stale']);self.assertEqual(a['input'],'不要改数据');out=b.resolve_approval(a['id'],True,a['baseRevision']);self.assertEqual(out['status'],'applied');self.assertEqual(len(b.rows('select * from calendar_events')),1);self.assertEqual(len(b.rows('select * from items')),1);n=len(b.rows('select * from change_log'));self.assertTrue(b.resolve_approval(a['id'],True,a['baseRevision'])['duplicate']);self.assertEqual(len(b.rows('select * from change_log')),n);self.assertEqual(b.rows('select status,resolved_at from chat_approvals')[0]['status'],'applied')
  finally:b.c.close()
 def test_stale_cannot_confirm_even_with_fresh_revision(self):
  b=GatewayBusiness(self.db)
  try:
   o=self.stage([{'type':'createCalendar','payload':self.cal(b)}]);b.command('setTargetIntensity',{'intensity':'relaxed'},'u',b.rev());self.assertTrue(b.pending_approvals()[0]['stale'])
   for rev in [o['revision'],b.rev()]:
    with self.assertRaises(Conflict):b.resolve_approval(o['jobId'],True,rev)
   self.assertEqual(b.rows('select * from calendar_events'),[]);b.resolve_approval(o['jobId'],False,o['revision'])
  finally:b.c.close()
 def test_all_other_protected_writes(self):
  b=GatewayBusiness(self.db)
  try:
   c=b.command('createCalendar',self.cal(b,'正常日程'),'c',b.rev())['calendarId'];k=b.command('setKnowledge',{'content':'真实偏好'},'k',b.rev())['knowledgeId']
   for typ,p in [('editCalendar',{'calendarId':c,'title':'错误'}),('cancelCalendar',{'calendarId':c}),('setKnowledge',{'knowledgeId':k,'content':'错误'}),('retireKnowledge',{'knowledgeId':k}),('setKnowledge',{'content':'虚构新增'})]:
    o=self.stage([{'type':typ,'payload':p}]);self.assertEqual(b.one('calendar_events',c)['title'],'正常日程');self.assertEqual(b.one('calendar_events',c)['status'],'confirmed');self.assertEqual(b.one('personal_knowledge',k)['content'],'真实偏好');self.assertEqual(b.one('personal_knowledge',k)['status'],'active');self.assertEqual(len(b.rows('select * from personal_knowledge')),1);b.resolve_approval(o['jobId'],False,o['revision'])
  finally:b.c.close()
 def test_invalid_mixed_batch_rolls_back_after_confirmation(self):
  b=GatewayBusiness(self.db)
  try:
   o=self.stage([{'type':'createItem','payload':{'title':'测试'}},{'type':'createCalendar','payload':{**self.cal(b),'endsAt':'invalid'}}]);before=b.rev()
   with self.assertRaises(ValueError):b.resolve_approval(o['jobId'],True,o['revision'])
   self.assertEqual(b.rev(),before);self.assertEqual(b.rows('select * from items'),[]);self.assertEqual(b.rows('select * from calendar_events'),[]);self.assertEqual(len(b.pending_approvals()),1)
  finally:b.c.close()
 def test_model_cannot_supply_confirmation_and_review_stays_readonly(self):
  b=GatewayBusiness(self.db)
  try:
   from test_gateway_rc1 import call
   with self.assertRaises(ValueError):run_chat(self.db,self.req(),lambda m,t:call('apply_changes',{'commands':[{'type':'createCalendar','payload':self.cal(b)}],'reply':'x','reason':'x','approval_revision':b.rev()}))
   with self.assertRaises(ValueError):run_chat(self.db,self.req(context={'entry':{'type':'review'}}),self.model([{'type':'createCalendar','payload':self.cal(b)}]))
   self.assertEqual(b.pending_approvals(),[]);self.assertEqual(b.rows('select * from calendar_events'),[])
  finally:b.c.close()
 def test_http_endpoint_requires_session_and_rejects_payload_substitution(self):
  b=GatewayBusiness(self.db)
  try:o=self.stage([{'type':'createCalendar','payload':self.cal(b)}])
  finally:b.c.close()
  s=make_server(self.db);threading.Thread(target=s.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{s.server_port}/api/approvals';p={'id':o['jobId'],'accept':True,'expectedRevision':o['revision']}
  def req(payload=None,auth=True):
   h={'Content-Type':'application/json'};h.update({'X-Weibu-Session':s.token} if auth else {});r=urllib.request.Request(url,json.dumps(payload).encode() if payload is not None else None,h);return json.loads(urllib.request.urlopen(r).read())
  try:
   for data in (None,p):
    with self.assertRaises(urllib.error.HTTPError) as e:req(data,False)
    self.assertEqual(e.exception.code,403)
   with self.assertRaises(urllib.error.HTTPError) as e:req({**p,'commands':[]})
   self.assertEqual(e.exception.code,400);self.assertEqual(len(req()['approvals']),1);self.assertEqual(req(p)['status'],'applied');self.assertEqual(req()['approvals'],[])
  finally:s.shutdown();s.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
