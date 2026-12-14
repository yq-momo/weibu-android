"""Current user-supplied evidence and a stored method are distinct. No automatic memory edit."""
import datetime as dt
import unittest

import test_mind_dialog as ui
from service import uid


class MethodConditionsTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.end = (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=2)).isoformat()
        self.method = self.t.command("setMethod",scope="制版",key="起步",content="先往样版上薄涂一遍油墨。")["knowledgeId"]
        self.t.command("setMethod",scope="摄影",key="起步",content="试拍一张灰卡")
        self.item = self.t.command("createItem",title="落日木刻",methodScope="制版")["itemId"]

    def condition(self,scope,message,expiry=None):
        return self.t.command("setKnowledge",kind="context",scope=scope,content=message,
                              validUntil=expiry or self.end)["knowledgeId"]

    def question(self,text,linked=True):
        p = ui.Provider(ui.propose([],reply="可以先核对手头的材料。"))
        r = self.t.send(text,p,conversationId=uid(),
                      refs=[dict(type="item",id=self.item)] if linked else [])
        self.assertEqual(r["status"],"succeeded")
        self.assertIs(r["approval"],False)
        return p

    def test_match_scope_via_link_deduplicates_the_rule_and_retains_actual_order(self):
        self.condition("摄影","相机不能用。")
        self.condition("制版","上星期没有纸。","2009-02-01T00:00:00Z")
        key = self.condition("制版","这两天手边只有描图纸，没有油墨。")
        p = self.question("按目前条件和惯例，这件事现在能做什么？先只聊。")
        d = p.record()
        check, = d["methodChecks"]
        self.assertEqual(check["scope"],"制版")
        self.assertEqual(check["match"],"linked_item")
        rule, = check["usual"]
        fact, = check["conditions"]
        self.assertEqual((rule["id"],rule["version"]),(self.method,1))
        self.assertEqual((fact["id"],fact["valid_until"],fact["certainty"]),(key,self.end,"user_stated"))
        self.assertNotIn("相机不能用",str(d))
        self.assertNotIn("上星期",str(d))
        self.assertNotIn("灰卡",str(d))
        self.assertEqual(str(d).count("薄涂一遍"),1)
        self.assertEqual(str(d).count("描图纸"),1)
        self.assertFalse(self.t.b.rows("SELECT * FROM decision_method_uses"))

    def test_related_condition_cannot_disappear_in_a_short_capture(self):
        self.condition("制版","参考图纸只有电子版。")
        self.condition("摄影","相机暂时不可用。")
        p = ui.Provider(ui.propose([],reply="先核对材料。"))
        self.t.send("帮我新建一个制版任务，先拆一个开头。",p)
        self.assertEqual(p.record()["methodChecks"][0]["match"],"literal_input")
        self.assertIn("电子版",str(p.calls[0][0]))
        self.assertNotIn("相机暂时",str(p.calls[0][0]))

    def test_a_one_off_exception_cannot_reveal_ignored_rule_via_linked_progress(self):
        self.condition("制版","只带了纸和笔。")
        p = self.question("这次不用以前的方法。我现在能做什么？先只讨论。")
        self.assertNotIn("methodChecks",p.record())
        self.assertNotIn("薄涂一遍",str(p.record()))
        self.assertIn("只带了纸和笔",str(p.record()))
        self.assertEqual(self.t.b.one("personal_knowledge",self.method)["status"],"active")

    def test_inferred_conditions_stay_candidates_and_never_override_current_evidence(self):
        from mind_memory import bind_conditions
        groups = [{"scope":"磨版","match":"linked_item","methods":[{"id":"r"}]}]
        candidates = [{"id":"i","scope":"磨版","kind":"context","certainty":"inferred"},
                      {"id":"u","scope":"磨版","kind":"context","certainty":"user_confirmed"},
                      {"id":"s","scope":"其他","kind":"context","certainty":"user_stated"}]
        d = {"personalMethods":groups,"scopedKnowledge":{"candidates":candidates,"more":True}}
        bind_conditions(d)
        self.assertEqual(d["methodChecks"][0]["conditions"],[candidates[1]])
        self.assertEqual(d["scopedKnowledge"]["candidates"],[candidates[0],candidates[2]])
        self.assertTrue(d["scopedKnowledge"]["more"])
        self.assertEqual(len(groups),1)
        self.assertEqual(len(candidates),3)
