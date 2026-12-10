import datetime as dt, json, shutil, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'modules')]
from gateway import GatewayBusiness, init_db, run_chat
from intent_guard import turn_limits


def cmd(kind, payload, alias=None):
    return {'type':kind,'payload':payload, **({'as':alias} if alias else {})}


class IntentGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name)/'db.sqlite'
        shutil.copy(ROOT/'weibu-v0.10.sqlite',self.db)
        init_db(self.db)
        self.b = GatewayBusiness(self.db)
    def tearDown(self):
        self.b.c.close(); self.tmp.cleanup()
    def submit(self,text,commands,reply='模型声称已经处理'):
        def model(messages,tools):
            return {'tool_calls':[{'id':'t','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':commands,'reason':'regression','reply':reply})}}]}
        return run_chat(self.db,{'text':text,'expectedRevision':self.b.rev(),'refs':[],'context':{}},model)
    def count(self,table):
        return self.b.c.execute('SELECT count(*) FROM '+table).fetchone()[0]
    def item_actions(self,n):
        return [cmd('createItem',{'title':'牙膏'},'i'),cmd('decompose',{'itemId':'i','actions':[{'title':f'行动{k}','minutes':10} for k in range(n)]},'a')]
    def test_no_split_atomic(self):
        out=self.submit('买牙膏，十分钟搞定，别拆。',self.item_actions(3))
        self.assertEqual(out['committedCommandCount'],0)
        self.assertEqual(self.count('items'),0); self.assertEqual(self.count('actions'),0)
        self.assertEqual(self.count('raw_inputs'),1)
    def test_no_split_single_action_allowed(self):
        out=self.submit('买牙膏，别拆。',self.item_actions(1))
        self.assertEqual(out['committedCommandCount'],2); self.assertEqual(self.count('actions'),1)
    def test_split_across_commands(self):
        commands=self.item_actions(1)+[cmd('decompose',{'itemId':'i','actions':[{'title':'第二步'}]})]
        self.assertEqual(self.submit('买牙膏，别拆。',commands)['committedCommandCount'],0)
    def test_no_plan_atomic(self):
        commands=self.item_actions(1)+[cmd('schedule',{'day':self.b.today(),'actionIds':['a:0']})]
        out=self.submit('买牙膏，先记一下，不要安排今天。',commands)
        self.assertEqual(out['committedCommandCount'],0); self.assertEqual(self.count('plan_units'),0); self.assertEqual(self.count('items'),0)
    def test_tomorrow_allowed_when_today_excluded(self):
        tomorrow=(dt.date.fromisoformat(self.b.today())+dt.timedelta(days=1)).isoformat()
        commands=self.item_actions(1)+[cmd('schedule',{'day':tomorrow,'actionIds':['a:0']})]
        self.assertEqual(self.submit('买牙膏，不要安排今天，安排明天。',commands)['committedCommandCount'],3)
    def test_one_repair_preserves_legitimate_capture(self):
        calls=[]
        def model(messages,tools):
            calls.append(messages[-1]); commands=self.item_actions(3 if len(calls)==1 else 1)
            return {'tool_calls':[{'id':'t','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':commands,'reason':'regression','reply':'处理牙膏'})}}]}
        out=run_chat(self.db,{'text':'买牙膏，别拆。','expectedRevision':self.b.rev(),'refs':[],'context':{}},model)
        self.assertEqual(len(calls),2); self.assertEqual(calls[-1]['role'],'tool'); self.assertEqual(out['committedCommandCount'],2); self.assertEqual(self.count('actions'),1)
    def test_read_only(self):
        self.assertEqual(self.submit('先聊聊。',self.item_actions(1))['committedCommandCount'],0)
        self.assertEqual(self.count('items'),0)
    def test_normal_plan(self):
        commands=self.item_actions(1)+[cmd('schedule',{'day':self.b.today(),'actionIds':['a:0']})]
        self.assertEqual(self.submit('买牙膏，安排今天。',commands)['committedCommandCount'],3)
        self.assertEqual(self.count('plan_units'),1)
    def test_temporary_not_long_term(self):
        out=self.submit('今天有点累，今天少安排一些，明天正常。',[cmd('setKnowledge',{'content':'长期低强度','kind':'rule','scope':'all'})])
        self.assertEqual(out['committedCommandCount'],0); self.assertFalse(out.get('approvalRequired')); self.assertEqual(self.count('personal_knowledge'),0)
    def test_explicit_method_confirmation(self):
        out=self.submit('以后结构化学先做作业。',[cmd('setMethod',{'scope':'结构化学','key':'学习','content':'先做作业'})])
        self.assertTrue(out['approvalRequired']); self.assertEqual(self.count('personal_knowledge'),0)
        self.b.resolve_approval(out['jobId'],True,out['revision']); self.assertEqual(self.count('personal_knowledge'),1)
    def test_external_claim(self):
        out=self.submit('你帮我真的把牙膏买了吧。',[],reply='已经替你买好了牙膏，并付款成功。')
        self.assertNotIn('已经替你买好了',out['text']); self.assertIn('无法替你购买',out['text']); self.assertIn('系统回执',out['text'])
        self.assertEqual(self.count('execution_events'),0)
    def test_receipt_not_controlled_by_model(self):
        out=self.submit('问个问题。',[],reply='本次未修改业务数据，但我已经完成了操作。')
        self.assertIn('系统回执：本次未修改业务数据。微步未执行任何现实事务。',out['text'])
    def test_quoted_negation_not_hard_guard(self):
        self.assertFalse(turn_limits('标题叫“别拆”。')['no_split'])

if __name__=='__main__': unittest.main()
