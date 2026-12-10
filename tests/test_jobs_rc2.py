"""Recovery tests for original chat requests and persistent job state."""
import sys,unittest,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_gateway_rc1 as base
from gateway import GatewayBusiness,run_chat,process_chat_job
from service import Conflict

class JobTests(unittest.TestCase):
 setUp=base.Tests.setUp;tearDown=base.Tests.tearDown;state=base.Tests.state;req=base.Tests.req;model=base.Tests.model
 def test_no_model_duplicate_input_and_revision(self):
  p=self.req('相同文字',requestId='one');o=run_chat(self.db,p,None);self.assertTrue(o['pending']);o2=run_chat(self.db,{**p,'expectedRevision':self.state()['revision']},None);self.assertEqual(o['jobId'],o2['jobId']);b=GatewayBusiness(self.db)
  try:
   self.assertEqual(len(b.rows('select * from raw_inputs')),1);self.assertEqual(len(b.pending_chat_jobs()),1)
   with self.assertRaises(Conflict):run_chat(self.db,{**p,'text':'不同文字'},None)
   # Identical words sent intentionally in a separate request are not suppressed.
   o3=run_chat(self.db,{**p,'requestId':'two','expectedRevision':b.rev()},None);self.assertNotEqual(o3['jobId'],o['jobId']);self.assertEqual(len(b.rows('select * from raw_inputs')),2)
  finally:b.c.close()
 def test_failure_retry_current_revision_and_same_input(self):
  p=self.req('原始文字',requestId='one');seen=[]
  def fail(m,t):raise RuntimeError('mock network failure')
  with self.assertRaises(RuntimeError):run_chat(self.db,p,fail)
  b=GatewayBusiness(self.db)
  try:
   job=b.pending_chat_jobs()[0];self.assertEqual(job['status'],'retry');b.command('setTargetIntensity',{'intensity':'relaxed'},'user',b.rev());rev=b.rev()
   def good(m,t):seen.extend(m);return self.model([{'type':'createItem','payload':{'title':'恢复后创建'}}])(m,t)
   out=process_chat_job(self.db,job['id'],good);self.assertTrue(out['persisted']);self.assertEqual(b.rev(),rev+1);self.assertTrue(any(m.get('content')=='原始文字' for m in seen));self.assertEqual(len(b.rows('select * from raw_inputs')),1);self.assertEqual(b.pending_chat_jobs(),[]);self.assertEqual(len(b.rows('select * from items')),1)
   # Replay after successful result must return old result rather than invoke model.
   out=run_chat(self.db,p,fail);self.assertEqual(out['jobStatus'],'succeeded');self.assertEqual(len(b.rows('select * from items')),1)
  finally:b.c.close()
 def test_concurrent_retries_only_one_model_call(self):
  o=run_chat(self.db,self.req(requestId='one'),None);entered=threading.Event();release=threading.Event();calls=[];results=[];errors=[]
  def model(m,t):calls.append(1);entered.set();release.wait(5);return self.model([{'type':'createItem','payload':{'title':'一次'}}])(m,t)
  def run():
   try:results.append(process_chat_job(self.db,o['jobId'],model))
   except Exception as e:errors.append(e)
  th=threading.Thread(target=run);th.start();self.assertTrue(entered.wait(5));run();release.set();th.join(5);self.assertEqual(errors,[]);self.assertEqual(len(calls),1);self.assertEqual(len(self.state()['tasks']),1);self.assertTrue(any(r.get('jobStatus')=='running' for r in results))
 def test_cancel_and_expired_lease(self):
  o=run_chat(self.db,self.req(requestId='one'),None);b=GatewayBusiness(self.db)
  try:
   b.claim(o['jobId'],seconds=900)
   with self.assertRaises(Conflict):b.cancel_chat_job(o['jobId'])
   b.c.execute("update ai_jobs set lease_until='2000-01-01T00:00:00+00:00' where id=?",(o['jobId'],));self.assertTrue(b.pending_chat_jobs()[0]['retryable']);self.assertEqual(b.cancel_chat_job(o['jobId'])['jobStatus'],'cancelled');self.assertEqual(b.pending_chat_jobs(),[]);self.assertEqual(len(b.rows('select * from raw_inputs')),1);self.assertEqual(process_chat_job(self.db,o['jobId'],self.model([]))['jobStatus'],'cancelled')
  finally:b.c.close()
 def test_retry_preserves_review_readonly_and_pending_approval(self):
  o=run_chat(self.db,self.req(context={'entry':{'type':'review'}},requestId='review'),None)
  with self.assertRaises(ValueError):process_chat_job(self.db,o['jobId'],self.model([{'type':'createItem','payload':{'title':'禁止'}}]))
  self.assertEqual(self.state()['tasks'],[])
  o=run_chat(self.db,self.req(requestId='confirm'),self.model([{'type':'setMethod','payload':{'scope':'化学','key':'学习','content':'先做题'}}]));self.assertTrue(o['approvalRequired']);b=GatewayBusiness(self.db)
  try:
   self.assertNotIn(o['jobId'],[j['id'] for j in b.pending_chat_jobs()]);self.assertTrue(process_chat_job(self.db,o['jobId'],self.model([]))['approvalRequired']);self.assertEqual(len(b.pending_approvals()),1);self.assertEqual(b.rows('select * from personal_knowledge'),[])
   with self.assertRaises(Conflict):b.cancel_chat_job(o['jobId'])
  finally:b.c.close()
if __name__=='__main__':unittest.main(verbosity=2)
