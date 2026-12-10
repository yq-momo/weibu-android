"""Additional service ownership and cancellation regression tests."""
import threading, unittest
import test_gateway_rc1 as base
from gateway import GatewayBusiness, run_chat, process_chat_job
from server import make_server

class RecoveryTests(unittest.TestCase):
 setUp=base.Tests.setUp;tearDown=base.Tests.tearDown;state=base.Tests.state;req=base.Tests.req;model=base.Tests.model
 def test_second_server_does_not_reset_live_lease(self):
  s=make_server(self.db)
  try:
   o=run_chat(self.db,self.req(requestId='live'),None);b=GatewayBusiness(self.db)
   try:
    lease=b.claim(o['jobId'],seconds=900)['lease_token']
    with self.assertRaises(OSError):make_server(self.db)
    self.assertEqual(b.chat_job(o['jobId'])['lease_token'],lease)
   finally:b.c.close()
  finally:s.server_close()
  s=make_server(self.db)
  try:
   b=GatewayBusiness(self.db)
   try:self.assertEqual(b.chat_job(o['jobId'])['status'],'retry')
   finally:b.c.close()
   result=process_chat_job(self.db,o['jobId'],self.model([{'type':'createItem','payload':{'title':'恢复后只创建一次'}}]))
   self.assertEqual(result['jobStatus'],'succeeded')
   b=GatewayBusiness(self.db)
   try:
    self.assertEqual(len(b.rows('SELECT id FROM raw_inputs')),1)
    self.assertEqual(len(b.rows('SELECT id FROM items')),1)
   finally:b.c.close()
  finally:s.server_close()
 def test_running_cancel_fences_delayed_proposal(self):
  o=run_chat(self.db,self.req(requestId='cancel'),None);started=threading.Event();release=threading.Event();out=[]
  def delayed(msg,tools):
   started.set();release.wait(5);return self.model([{'type':'createItem','payload':{'title':'禁止迟到写入'}}])(msg,tools)
  t=threading.Thread(target=lambda:out.append(process_chat_job(self.db,o['jobId'],delayed)));t.start()
  try:
   self.assertTrue(started.wait(5));b=GatewayBusiness(self.db)
   try:self.assertEqual(b.cancel_chat_job(o['jobId'])['jobStatus'],'cancelled')
   finally:b.c.close()
  finally:release.set();t.join(5)
  self.assertFalse(t.is_alive());self.assertEqual(out[0]['jobStatus'],'cancelled')
  b=GatewayBusiness(self.db)
  try:
   self.assertEqual(len(b.rows('SELECT id FROM raw_inputs')),1)
   self.assertEqual(b.rows('SELECT id FROM items'),[])
  finally:b.c.close()
