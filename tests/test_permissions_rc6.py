import sys,tempfile,shutil,unittest,json,threading,urllib.request,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db,run_chat,DEFAULT_PERMISSIONS,COMMAND_GROUP,WRITE
from server import make_server
from service import Conflict
from test_gateway_rc1 import call

class PermissionsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',self.db);init_db(self.db);self.b=GatewayBusiness(self.db)
 def tearDown(self):self.b.c.close();self.tmp.cleanup()
 def set_policy(self,**kw):return self.b.set_permissions({**self.b.permissions(),**kw},self.b.rev())
 def req(self,**kw):return {'text':'测试任务','expectedRevision':self.b.rev(),'refs':[],'context':{},**kw}
 def submit(self,commands):return run_chat(self.db,self.req(),lambda m,t:call('apply_changes',{'commands':commands,'reply':'模型声称已处理','reason':'test'}))
 def test_complete_mapping_and_default(self):
  self.assertEqual(set(COMMAND_GROUP),WRITE);self.assertEqual(self.b.permissions(),DEFAULT_PERMISSIONS)
  for key in ('calendar','knowledge'):
   with self.assertRaises(ValueError):self.set_policy(**{key:'auto'})
  with self.assertRaises(ValueError):self.set_policy(unknown='auto')
  with self.assertRaises(ValueError):self.b.set_permissions({},self.b.rev())
 def test_deny_batch_is_atomic_and_manual_still_allowed(self):
  self.set_policy(planning='deny');out=self.submit([{'type':'createItem','payload':{'title':'测试'},'as':'i'},{'type':'decompose','payload':{'itemId':'i','actions':[{'title':'阅读','minutes':20}]},'as':'a'},{'type':'schedule','payload':{'day':self.b.today(),'actionIds':['a:0']}}]);self.assertIn('当前 AI 权限禁止',out['text']);self.assertEqual(self.b.rows('select * from items'),[]);self.assertEqual(self.b.rows('select * from actions'),[])
  i=self.b.command('createItem',{'title':'用户事项'},'i',self.b.rev())['itemId'];a=self.b.command('createAction',{'itemId':i,'title':'阅读','minutes':20},'a',self.b.rev())['actionId'];self.b.command('schedule',{'day':self.b.today(),'actionIds':[a]},'s',self.b.rev());self.assertEqual(len(self.b.rows('select * from plan_units')),1)
 def test_confirm_new_group_and_reject(self):
  self.set_policy(intake='confirm');out=self.submit([{'type':'createItem','payload':{'title':'待确认'}}]);self.assertTrue(out['approvalRequired']);self.assertEqual(self.b.rows('select * from items'),[]);self.b.resolve_approval(out['jobId'],True,out['revision']);self.assertEqual(len(self.b.rows('select * from items')),1)
  out=self.submit([{'type':'createItem','payload':{'title':'拒绝'}}]);self.b.resolve_approval(out['jobId'],False,out['revision']);self.assertEqual(len(self.b.rows('select * from items')),1)
 def test_policy_change_invalidates_old_approval_and_inflight(self):
  self.set_policy(intake='confirm');out=self.submit([{'type':'createItem','payload':{'title':'旧提案'}}]);self.set_policy(intake='deny');self.assertTrue(self.b.pending_approvals()[0]['stale'])
  with self.assertRaises(Conflict):self.b.resolve_approval(out['jobId'],True,self.b.rev())
  self.b.resolve_approval(out['jobId'],False,out['revision']);self.set_policy(intake='auto')
  def model(m,t):
   self.set_policy(intake='deny');return call('apply_changes',{'commands':[{'type':'createItem','payload':{'title':'在途提案'}}],'reply':'x','reason':'x'})
  with self.assertRaises(Conflict):run_chat(self.db,self.req(),model)
  self.assertEqual(self.b.rows('select * from items'),[])
 def test_persistence_and_model_policy(self):
  self.set_policy(knowledge='deny',actions='confirm');other=GatewayBusiness(self.db)
  try:self.assertEqual(other.permissions(),self.b.permissions())
  finally:other.c.close()
  def model(m,t):
   self.assertIn('当前用户设置的写入权限',m[0]['content']);self.assertIn('"mode":"deny"',m[0]['content']);return call('apply_changes',{'commands':[],'reply':'仅回复','reason':'test'})
  run_chat(self.db,self.req(),model)
  out=self.submit([{'type':'setMethod','payload':{'scope':'化学','key':'学习','content':'测试'}}]);self.assertIn('长期个人认知',out['text']);self.assertEqual(self.b.rows('select * from personal_knowledge'),[])
 def test_protected_finish_floor(self):
  i=self.b.command('createItem',{'title':'已达成'},'i',self.b.rev())['itemId'];out=self.submit([{'type':'finishItem','payload':{'itemId':i}}]);self.assertTrue(out['approvalRequired']);self.assertEqual(self.b.one('items',i)['status'],'active')
 def test_http_authorization_and_revision(self):
  s=make_server(self.db);threading.Thread(target=s.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{s.server_port}/api/ai-permissions'
  def req(p=None,auth=True):
   h={'Content-Type':'application/json'};h.update({'X-Weibu-Session':s.token} if auth else {});r=urllib.request.Request(url,json.dumps(p).encode() if p is not None else None,h);return json.loads(urllib.request.urlopen(r).read())
  try:
   p={'permissions':{**DEFAULT_PERMISSIONS,'planning':'confirm'},'expectedRevision':self.b.rev()}
   for data in [None,p]:
    with self.assertRaises(urllib.error.HTTPError) as e:req(data,False)
    self.assertEqual(e.exception.code,403)
   out=req(p);self.assertTrue(out['ok']);self.assertEqual(req()['permissions']['planning'],'confirm')
   with self.assertRaises(urllib.error.HTTPError) as e:req(p)
   self.assertEqual(e.exception.code,409)
  finally:s.shutdown();s.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
