"""Independent regression of the approved FIFO and durable reply semantics."""
import json, threading, time, urllib.request, urllib.error
import test_gateway_rc1 as base
from gateway import GatewayBusiness, ModelError
from server import make_server
from service import Conflict, now
from chat_queue import history, submit, seen, reset_errors, step
from review import Review

class QueueTests(base.unittest.TestCase):
 setUp=base.Tests.setUp;tearDown=base.Tests.tearDown;state=base.Tests.state;req=base.Tests.req;model=base.Tests.model
 def wait(self,predicate,timeout=5):
  end=time.monotonic()+timeout
  while time.monotonic()<end:
   if predicate():return
   time.sleep(.03)
  self.fail('timed out')
 def test_fifo_new_raw_does_not_stale_running_and_cancel(self):
  entered=threading.Event();release=threading.Event();calls=[]
  def model(msgs,tools):
   calls.append(msgs);entered.set();release.wait(5)
   return self.model([],reply='回复'+str(len(calls)))(msgs,tools)
  s=make_server(self.db,model=model)
  try:
   rev=self.state()['revision'];a=submit(self.db,self.req('第一条',requestId='a'));s.worker.wake.set();self.assertTrue(entered.wait(5))
   b=submit(self.db,self.req('第二条',requestId='b'));c=submit(self.db,self.req('取消这条',requestId='c'));self.assertEqual(self.state()['revision'],rev)
   g=GatewayBusiness(self.db)
   try:
    self.assertEqual(g.chat_job(a['jobId'])['status'],'running')
    with self.assertRaises(Conflict):g.cancel_chat_job(a['jobId'])
    g.cancel_chat_job(c['jobId']);self.assertEqual(len(g.rows('SELECT id FROM raw_inputs')),3)
   finally:g.c.close()
   release.set();self.wait(lambda:all(m['status']=='succeeded' for m in history(self.db)['messages']))
   h=history(self.db)['messages'];self.assertEqual([m['text'] for m in h],['第一条','第二条']);self.assertEqual([m['reply'][:3] for m in h],['回复1','回复2']);self.assertEqual(len(calls),2)
   self.assertIn('原始发送时间',str(calls[1]));self.assertNotIn('取消这条',str(calls[1]));self.assertEqual(self.state()['revision'],rev+2)
   self.assertTrue(all(m['unread'] for m in h));seen(self.db,[{'jobId':h[0]['jobId'],'replyVersion':h[0]['replyVersion']}]);self.assertEqual([m['unread'] for m in history(self.db)['messages']],[False,True]);self.assertEqual(submit(self.db,self.req('第二条',requestId='b'))['jobId'],b['jobId'])
  finally:release.set();s.server_close()
  s=make_server(self.db)
  try:self.assertEqual([m['unread'] for m in history(self.db)['messages']],[False,True]);self.assertEqual(len(history(self.db)['messages']),2)
  finally:s.server_close()
 def test_error_blocks_fifo_and_config_resumes(self):
  s=make_server(self.db)
  try:
   a=submit(self.db,self.req('第一条',requestId='a'));b=submit(self.db,self.req('第二条',requestId='b'));s.worker.wake.set();self.wait(lambda:history(self.db)['messages'][0]['errorCode']=='unconfigured')
   def fail(m,t):raise ModelError('auth','secret must not surface',401)
   with s.config_lock:s.model=fail;reset_errors(self.db);s.worker.wake.set()
   self.wait(lambda:history(self.db)['messages'][0]['errorCode']=='auth');self.assertNotIn('secret',str(history(self.db)));self.assertEqual(history(self.db)['messages'][1]['status'],'queued')
   with s.config_lock:s.model=self.model([]);reset_errors(self.db);s.worker.wake.set()
   self.wait(lambda:all(m['status']=='succeeded' for m in history(self.db)['messages']))
  finally:s.server_close()
 def test_exclusive_restart_lease(self):
  s=make_server(self.db)
  try:
   a=submit(self.db,self.req(requestId='a'));g=GatewayBusiness(self.db)
   try:
    g.claim(a['jobId'],900)
    with self.assertRaises(OSError):make_server(self.db)
    self.assertEqual(g.chat_job(a['jobId'])['status'],'running')
   finally:g.c.close()
  finally:s.server_close()
  s=make_server(self.db)
  try:self.assertEqual(history(self.db)['messages'][0]['status'],'retry')
  finally:s.server_close()
 def test_cancelled_outbox_is_durable_and_not_delivered(self):
  s=make_server(self.db)
  try:
   x=submit(self.db,self.req('取消但保留原话',requestId='cancel'),cancelled=True);self.assertEqual(x['jobStatus'],'cancelled');self.assertEqual(history(self.db)['messages'],[])
   b=GatewayBusiness(self.db)
   try:self.assertEqual(b.chat_job(x['jobId'])['text'],'取消但保留原话')
   finally:b.c.close()
   self.assertEqual(submit(self.db,self.req('取消但保留原话',requestId='cancel'),cancelled=True)['jobId'],x['jobId'])
   y=submit(self.db,self.req('当前可见原话',requestId='current'));z=submit(self.db,self.req('未来排队原话',requestId='next'));r=Review(self.db,visible_chat_input=y['inputId'])
   try:self.assertIsNone(r.get('input',x['inputId']));self.assertIsNone(r.get('input',z['inputId']));self.assertIsNotNone(r.get('input',y['inputId']));self.assertNotIn('未来排队原话',str(r.review_period(1)))
   finally:r.c.close()
  finally:s.server_close()
 def test_network_error_automatically_recovers_in_order(self):
  s=make_server(self.db)
  try:
   a=submit(self.db,self.req('第一条',requestId='first'));b=submit(self.db,self.req('第二条',requestId='second'));calls=[]
   def flaky(m,t):
    calls.append(m)
    if len(calls)==1:raise ModelError('network','not public')
    return self.model([])(m,t)
   self.assertFalse(step(self.db,flaky));self.assertEqual(history(self.db)['messages'][0]['errorCode'],'network');self.assertFalse(step(self.db,flaky));self.assertEqual(len(calls),1)
   g=GatewayBusiness(self.db)
   try:g.c.execute('UPDATE ai_jobs SET available_at=? WHERE id=?',(now(),a['jobId']))
   finally:g.c.close()
   self.assertTrue(step(self.db,flaky));self.assertTrue(step(self.db,flaky));self.assertEqual([m['status'] for m in history(self.db)['messages']],['succeeded','succeeded']);self.assertEqual(len(calls),3)
  finally:s.server_close()
