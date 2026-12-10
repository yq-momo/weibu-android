import sys,tempfile,shutil,unittest,json,threading,urllib.request,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db,run_chat
from server import make_server
from service import Conflict

def call(name,args):return {'content':None,'tool_calls':[{'id':'t1','type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',self.db);init_db(self.db)
 def tearDown(self):self.tmp.cleanup()
 def state(self):
  b=GatewayBusiness(self.db)
  try:return b.projection()
  finally:b.c.close()
 def req(self,text='完成作业',**kw):return {'text':text,'expectedRevision':self.state()['revision'],'refs':[],'context':{'source':'business'},**kw}
 def model(self,commands,reply='已处理',reason='依据用户明确要求'):
  return lambda m,t:call('apply_changes',{'commands':commands,'reply':reply,'reason':reason})
 def test_create_decompose_schedule_atomic(self):
  d=self.state()['today'];out=run_chat(self.db,self.req(),self.model([{'type':'createItem','payload':{'title':'作业'},'as':'t'},{'type':'decompose','payload':{'itemId':'t','actions':[{'title':'完成习题','minutes':40}]},'as':'a'},{'type':'schedule','payload':{'day':d,'actionIds':['a:0'],'baseline':True}}]));self.assertTrue(out['persisted']);s=self.state();self.assertEqual(len(s['tasks']),1);self.assertEqual(len(s['plans'][0]['baselineActionIds']),1)
  b=GatewayBusiness(self.db);self.assertGreater(b.c.execute('select count(*) from change_log').fetchone()[0],0);b.c.close()
 def test_invalid_batch_rolls_back(self):
  with self.assertRaises(ValueError):run_chat(self.db,self.req(),self.model([{'type':'createItem','payload':{'title':'作业'}},{'type':'complete','payload':{'actionId':'x'}}]))
  self.assertEqual(self.state()['tasks'],[]);b=GatewayBusiness(self.db);self.assertEqual(b.c.execute('select count(*) from raw_inputs').fetchone()[0],1);b.c.close()
 def test_review_readonly(self):
  with self.assertRaises(ValueError):run_chat(self.db,self.req(context={'entry':{'type':'review','kind':'period'}}),self.model([{'type':'createItem','payload':{'title':'作业'}}]))
  self.assertEqual(self.state()['tasks'],[])
 def test_review_tool(self):
  seen=[]
  def m(msgs,tools):
   seen.append(msgs[-1]);return call('review',{'mode':'period','days':3}) if len(seen)==1 else call('apply_changes',{'commands':[],'reply':'记录有限','reason':'复盘'})
  out=run_chat(self.db,self.req('复盘三天',context={'entry':{'type':'review','kind':'period'}}),m);self.assertTrue(out['persisted']);self.assertIn('coverage',seen[-1]['content'])
 def test_stale_rejected(self):
  def m(msgs,tools):
   b=GatewayBusiness(self.db);b.command('setTargetIntensity',{'intensity':'relaxed'},'u',b.rev());b.c.close();return call('apply_changes',{'commands':[{'type':'createItem','payload':{'title':'作业'}}],'reason':'x','reply':'x'})
  with self.assertRaises(Conflict):run_chat(self.db,self.req(),m)
  self.assertEqual(self.state()['tasks'],[])
 def test_no_model_saves_raw(self):
  o=run_chat(self.db,self.req(),None);self.assertTrue(o['pending']);self.assertEqual(self.state()['tasks'],[])
 def test_no_secrets_and_scope(self):
  b=GatewayBusiness(self.db);b.command('setMethod',{'scope':'结构化学','key':'学习','content':'先作业'},'u',b.rev());b.c.close()
  def m(msgs,tools):
   s=json.dumps(msgs,ensure_ascii=False);self.assertNotIn('lease_token',s);self.assertNotIn('先作业',s);return call('apply_changes',{'commands':[],'reason':'x','reply':'x'})
  run_chat(self.db,self.req(),m)
 def test_method_explicit(self):
  o=run_chat(self.db,self.req('结构化学以后先做作业'),self.model([{'type':'setMethod','payload':{'scope':'结构化学','key':'学习','content':'先作业'}}]));self.assertTrue(o['approvalRequired']);b=GatewayBusiness(self.db);self.assertEqual(b.methods_for_scope('结构化学')['methods'],[]);b.resolve_approval(o['jobId'],True,o['revision']);self.assertEqual(b.methods_for_scope('结构化学')['methods'][0]['content'],'先作业');b.c.close()
 def test_http_auth_config_and_chat(self):
  s=make_server(self.db,model=self.model([{'type':'createItem','payload':{'title':'任务','status':'suspended'}}]));threading.Thread(target=s.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{s.server_port}'
  def get(path,p=None,auth=True):
   h={'X-Weibu-Session':s.token,'Content-Type':'application/json'} if auth else {};r=urllib.request.Request(url+path,json.dumps(p).encode() if p is not None else None,h);return json.loads(urllib.request.urlopen(r).read())
  try:
   with self.assertRaises(urllib.error.HTTPError):get('/api/state',auth=False)
   self.assertTrue(get('/api/chat',self.req())['persisted']);state=get('/api/state');self.assertEqual(state['tasks'][0]['status'],'suspended');self.assertNotIn('key',get('/api/model-config'));r=get('/api/command',{'type':'setPlanningIntensity','intensity':'low','opId':'test','expectedRevision':state['revision']});self.assertEqual(r['state']['planningSettings']['intensity'],'low')
  finally:s.shutdown();s.server_close()
if __name__=='__main__':unittest.main()
