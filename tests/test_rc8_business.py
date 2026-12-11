import json, shutil, tempfile, threading, unittest, urllib.request
from pathlib import Path
from test_gateway_rc1 import ROOT, call
from gateway import GatewayBusiness, init_db, run_chat
from server import make_server
from service import uid

class BusinessRC8(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db';shutil.copy(ROOT/'weibu-v0.10.sqlite',self.db);init_db(self.db);self.b=GatewayBusiness(self.db)
 def tearDown(self):self.b.c.close();self.tmp.cleanup()
 def cmd(self,k,p):return self.b.command(k,p,uid(),self.b.rev())
 def item(self,title='求职行动方案'):return self.cmd('createItem',{'title':title})['itemId']
 def action(self,i,title):return self.cmd('createAction',{'itemId':i,'title':title,'minutes':10})['actionId']
 def req(self,**kw):return {'text':'一次完成，不拆分','expectedRevision':self.b.rev(),'requestId':uid(),'refs':[],'context':{},**kw}
 def model(self,commands,reply='已保存'):return lambda m,t:call('apply_changes',{'commands':commands,'reply':reply,'reason':'测试'})
 def test_replace_six_with_one_atomic(self):
  i=self.item();old=[self.action(i,str(n)) for n in range(6)]
  unit=self.cmd('schedule',{'day':self.b.today(),'actionIds':[old[0]]})['unitId']
  p={'itemId':i,'actionIds':old,'actions':[{'title':'一次完成','minutes':60,'completionCriterion':'五项材料并提交'}],'outcome':'个人提交'}
  out=run_chat(self.db,self.req(),self.model([{'type':'replaceActions','payload':p}]))
  self.assertTrue(out['approvalRequired']);self.assertEqual(len(self.b.projection()['actions']),6)
  self.b.resolve_approval(out['jobId'],True,out['revision']);state=self.b.projection();self.assertEqual(len(state['actions']),1);self.assertEqual(state['actions'][0]['minutes'],60);self.assertEqual(self.b.one('plan_units',unit)['status'],'returned');self.assertEqual(self.b.rows('select * from execution_events'),[]);self.assertEqual(self.b.one('items',i)['outcome'],'个人提交');self.assertEqual(len(state['readyActionIds']),1)
 def test_invalid_replacement_rolls_back(self):
  i=self.item();a=self.action(i,'原行动');u=self.cmd('schedule',{'day':self.b.today(),'actionIds':[a]})['unitId'];rev=self.b.rev()
  with self.assertRaises(ValueError):self.cmd('replaceActions',{'itemId':i,'actionIds':[a],'actions':[{'title':'无效','minutes':0}]})
  self.assertEqual(self.b.rev(),rev);self.assertEqual(self.b.one('actions',a)['status'],'pending');self.assertEqual(self.b.one('plan_units',u)['status'],'scheduled')
 def test_delete_item_and_completed_protection(self):
  i=self.item('错误产品反馈');a=self.action(i,'不应为待办');self.cmd('deleteItem',{'itemId':i});self.assertEqual(self.b.projection()['actions'],[]);self.assertEqual(self.b.projection()['tasks'],[]);self.assertEqual(self.b.one('actions',a)['status'],'deleted')
  i=self.item();a=self.action(i,'已完成');self.cmd('complete',{'actionId':a})
  for k,p in [('deleteAction',{'actionId':a}),('deleteItem',{'itemId':i})]:
   with self.assertRaises(ValueError):self.cmd(k,p)
 def test_partial_and_core_protected(self):
  i=self.item();a=self.action(i,'a');b=self.action(i,'b');u=self.cmd('schedule',{'day':self.b.today(),'actionIds':[a,b],'protection':'core'})['unitId'];self.cmd('complete',{'actionId':a})
  with self.assertRaises(ValueError):self.cmd('deleteAction',{'actionId':b})
  self.assertEqual(self.b.one('plan_units',u)['status'],'scheduled');self.assertEqual(self.b.one('actions',b)['status'],'pending')
 def test_delete_ai_confirmation(self):
  i=self.item();a=self.action(i,'未定');o=run_chat(self.db,self.req(),self.model([{'type':'deleteAction','payload':{'actionId':a}}]));self.assertTrue(o['approvalRequired']);self.b.resolve_approval(o['jobId'],False,o['revision']);self.assertEqual(self.b.one('actions',a)['status'],'pending')
 def test_no_changes_receipt(self):
  o=run_chat(self.db,self.req(),self.model([],'已记录'));self.assertEqual(o['committedCommandCount'],0);self.assertIn('本次未修改业务数据',o['text']);self.assertEqual(self.b.projection()['tasks'],[])
 def test_feedback_chat_no_model_and_exact_retry(self):
  s=make_server(self.db,model=lambda *a:self.fail('feedback must not call model'));threading.Thread(target=s.serve_forever,daemon=True).start()
  def req(path,p=None):
   r=urllib.request.Request(f'http://127.0.0.1:{s.server_port}'+path,json.dumps(p).encode() if p is not None else None,{'Content-Type':'application/json','X-Weibu-Session':s.token});return json.loads(urllib.request.urlopen(r).read())
  try:
   text='关于微步，我想反馈：\n增加删除入口。';p=self.req(text=text);o=req('/api/chat',p);self.assertTrue(o['persisted']);self.assertEqual(o,req('/api/chat',p));self.assertEqual(req('/api/product-feedback')['records'][0]['text'],text);self.assertEqual(len(req('/api/product-feedback')['records']),1);self.assertEqual(self.b.rows('select * from ai_jobs'),[]);self.assertEqual(self.b.projection()['tasks'],[])
  finally:s.shutdown();s.server_close()
