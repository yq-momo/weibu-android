"""Dedicated reflection evidence, authorization and follow-up approval regressions."""
import json, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness, init_db, run_chat
from reflection import ago
from reflection_skill import ReflectionSkill, MODE, DISPLAY_TEXT, SOURCES

def call(name,args):
 return {'type':'function','id':name,'function':{'name':name,'arguments':json.dumps(args)}}

class ReflectionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',self.db);init_db(self.db)
 def tearDown(self):self.tmp.cleanup()
 def request(self,text=DISPLAY_TEXT,mode=MODE):
  b=GatewayBusiness(self.db)
  try:return {'text':text,'expectedRevision':b.rev(),'context':{'entry':{'type':mode}}}
  finally:b.c.close()
 def test_evidence_real_history_and_pagination(self):
  b=GatewayBusiness(self.db)
  try:
   with patch('gateway.now',return_value=ago(days=8)):b.save_input({'text':'用户真实测试反馈0','expectedRevision':b.rev(),'requestId':'0'})
   for n in range(1,10):run_chat(self.db,{'text':f'用户真实测试反馈{n}','expectedRevision':b.rev(),'requestId':str(n)},lambda m,t:{'content':'已回复'})
   b.save_input({'text':'未发送原话','expectedRevision':b.rev(),'requestId':'unsent'})
   b.command('setMethod',{'scope':'化学','key':'学习','content':'先做作业'},'method',b.rev())
   q,_,_=b.save_input({'text':DISPLAY_TEXT,'expectedRevision':b.rev(),'context':{'entry':{'type':MODE}}})
   skill=ReflectionSkill(b,b.chat_job(q['jobId']));a=skill.read('conversation');z=skill.read('conversation',a['nextOffset']);rows=a['records']+z['records']
   self.assertEqual(len(rows),9);self.assertNotIn('用户真实测试反馈0',[r['text'] for r in rows]);self.assertNotIn(DISPLAY_TEXT,[r['text'] for r in rows]);self.assertIsNone(z['nextOffset'])
   self.assertEqual(skill.read('knowledge')['records'][0]['content'],'先做作业');self.assertTrue(skill.read('knowledge_changes')['records'])
   with self.assertRaises(ValueError):skill.read('conversation',-1)
   with self.assertRaises(ValueError):skill.read('calendar')
  finally:b.c.close()
 def test_no_unread_evidence_or_generic_tools(self):
  for name,args in [('finish_reflection',{'reply':'没有查资料'}),('get_context',{'scene':'plan'}),('apply_changes',{'commands':[],'reason':'x','reply':'x'})]:
   with self.assertRaises(ValueError):run_chat(self.db,self.request(),lambda m,t:{'tool_calls':[call(name,args)]})
  b=GatewayBusiness(self.db)
  try:self.assertFalse(b.rows('SELECT * FROM personal_knowledge'));self.assertFalse(b.pending_approvals())
  finally:b.c.close()
 def test_review_then_confirm_knowledge_separately(self):
  def reflect(m,t):
   if not any(x['role']=='tool' for x in m):return {'tool_calls':[call('read_reflection_evidence',{'kind':k})|{'id':k} for k in SOURCES]}
   return {'tool_calls':[call('finish_reflection',{'reply':'建议以后先核对学习方法，你同意吗？'})]}
  self.assertTrue(run_chat(self.db,self.request(),reflect)['persisted'])
  b=GatewayBusiness(self.db)
  try:self.assertFalse(b.rows('SELECT * FROM personal_knowledge'))
  finally:b.c.close()
  out=run_chat(self.db,self.request('同意以后先核对学习方法','chat'),lambda m,t:{'tool_calls':[call('apply_changes',{'commands':[{'type':'setKnowledge','payload':{'kind':'rule','content':'先核对学习方法'}}],'reason':'用户同意','reply':'请确认'})]})
  self.assertTrue(out['approvalRequired']);b=GatewayBusiness(self.db)
  try:
   self.assertFalse(b.rows('SELECT * FROM personal_knowledge'));b.resolve_approval(out['jobId'],True,out['revision']);self.assertEqual(b.rows('SELECT content FROM personal_knowledge')[0]['content'],'先核对学习方法')
  finally:b.c.close()
