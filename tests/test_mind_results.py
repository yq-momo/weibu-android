"""A reported result, a checkmark and a task's objective are different facts."""
import datetime as dt
import json
import unittest
from unittest.mock import patch

import test_mind_dialog as ui
from service import uid


class ResultEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.item,self.action = self.t.ready("联系场馆",10)
        self.t.command("editItem",itemId=self.item,outcome="包下两间教室")
        self.a = dict(type="action",id=self.action)
        self.i = dict(type="item",id=self.item)

    def check(self):
        self.t.command("complete",actionId=self.action)

    def report(self,value="只订到一间。"):
        self.t.command("editItem",itemId=self.item,progress=value)

    def evidence(self,refs=None,text="只核对这件事，进展和勾选，哪一个先保存？再说明进展内容。",**kw):
        p = ui.Provider(ui.propose([],reply="按保存记录核对。"))
        row = self.t.send(text,p,refs=refs if refs is not None else [self.a],conversationId=uid(),**kw)
        return p.record().get("resultCheck"),(row.get("receipt") or {}).get("resultCheck")

    def test_report_before_check_and_same_instant_still_ordered_without_ids(self):
        stamp = dt.datetime.now(dt.timezone.utc)
        class Tick(dt.datetime):
            @classmethod
            def now(cls,tz=None):
                return stamp.astimezone(tz)
        with patch.object(dt,"datetime",Tick):
            self.report()
            self.check()
        check,proof = self.evidence()
        self.assertEqual(check["order"],"先更新事项进展，后勾选行动")
        self.assertEqual(check["savedOrder"][0]["at"],check["savedOrder"][1]["at"])
        self.assertEqual(check["goal"],"包下两间教室")
        self.assertEqual(check["progress"],"只订到一间。")
        self.assertEqual(proof["savedOrder"],check["savedOrder"])
        self.assertEqual(proof["order"],check["order"])
        self.assertNotIn("只订到一间",json.dumps(proof,ensure_ascii=False))
        self.assertNotIn(self.action,json.dumps(proof))
        self.assertNotIn(self.item,json.dumps(check))

    def test_current_report_after_check_is_not_reordered_by_other_edits(self):
        self.check()
        self.report()
        self.t.command("editItem",itemId=self.item,title="订教室")
        for ref in (self.a,self.i):
            check,proof = self.evidence([ref])
            self.assertEqual(check["order"],"先勾选行动，后更新事项进展")
            self.assertEqual([e["via"] for e in check["savedOrder"]],["手动","手动"])
            self.assertEqual(proof["itemTitle"],"订教室")
        self.assertEqual(self.b.one("items",self.item)["status"],"active")

    def test_clear_retains_only_the_fact_of_clearing_and_undo_is_not_a_success(self):
        self.check()
        self.report("不应重现的内容")
        self.report(None)
        self.t.command("undoComplete",actionId=self.action)
        check,proof = self.evidence()
        self.assertEqual(check["order"],"先清除事项进展，后撤销勾选")
        self.assertEqual(check["progressState"],"已清除")
        self.assertNotIn("不应重现",json.dumps([check,proof],ensure_ascii=False))
        self.assertEqual(self.b.one("actions",self.action)["status"],"pending")
        self.check()
        self.assertEqual(self.evidence()[0]["order"],"先清除事项进展，后勾选行动")

    def test_same_title_and_sibling_do_not_supply_a_missing_toggle(self):
        other,action = self.t.ready("联系场馆",10)
        self.t.command("editItem",itemId=other,progress="另一组明确同意")
        self.t.command("complete",actionId=action)
        sibling = self.t.command("decompose",itemId=self.item,actions=[dict(title="确认门牌")])["actionIds"][0]
        self.t.command("complete",actionId=sibling)
        self.assertEqual(self.evidence(),(None,None))
        self.report()
        check,proof = self.evidence()
        self.assertNotIn("另一组",json.dumps([check,proof],ensure_ascii=False))
        self.assertNotIn("order",check)
        self.assertNotIn("actionTitle",proof)
        self.assertEqual(self.evidence([self.i])[0]["actionTitle"],"确认门牌")
        self.assertEqual(self.evidence([self.a,self.i]),(None,None))

    def test_declaration_from_chat_is_attributed_and_does_not_mark_the_step(self):
        text = "只订到一间。帮我记下进展。"
        self.t.send(text,ui.propose([ui.command("editItem",itemId=self.item,progress="只订到一间。")],text),
                    refs=[self.a])
        check,_ = self.evidence()
        self.assertEqual(check["savedOrder"][0]["via"],"对话")
        self.assertEqual(len(check["savedOrder"]),1)
        self.assertEqual(self.b.one("actions",self.action)["status"],"pending")
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertFalse(self.b.pending_approvals())

    def test_no_automatic_citation_in_an_unrelated_turn_or_period_review(self):
        self.report()
        self.check()
        self.assertIsNone(self.evidence(text="这件事可以怎么开始？只说建议。")[1])
        self.assertEqual(self.evidence(refs=[]),(None,None))
        self.assertEqual(self.evidence(context={"entry":{"type":"review","kind":"period"}}),(None,None))


    def test_direct_order_uses_persistence_order_even_on_one_clock_tick_both_directions(self):
        stamp = dt.datetime.now(dt.timezone.utc)
        class Tick(dt.datetime):
            @classmethod
            def now(cls,tz=None):
                return stamp.astimezone(tz)
        questions = ("只核对这件事，进展和勾选，哪一个先保存？",
                     "这件最后一次保存进展和打勾，哪个更晚？请只核对保存顺序。")
        with patch.object(dt,"datetime",Tick):
            self.report()
            self.check()
            for expected in ("先更新事项进展，后勾选行动","先勾选行动，后更新事项进展"):
                for question in questions:
                    p = ui.Provider({"content":"这条不该调用模型"})
                    row = self.t.send(question,p,refs=[self.a],conversationId=uid())
                    self.assertFalse(p.calls)
                    self.assertEqual(row["receipt"]["local"],"order")
                    self.assertTrue(row["reply"].startswith(expected+"。"))
                    evidence = row["receipt"]["resultCheck"]
                    self.assertEqual(evidence["order"],expected)
                    self.assertNotIn("progress",evidence)
                    self.assertEqual(evidence["savedOrder"][0]["at"],evidence["savedOrder"][1]["at"])
                self.report("对方改口，只能借周二。")
        self.assertEqual(self.b.one("actions",self.action)["status"],"completed")
        self.assertFalse(self.b.pending_approvals())

    def test_direct_order_must_not_answer_the_wrong_question(self):
        from pathlib import Path
        import mind_results
        corpus = Path(__file__).resolve().parents[1]/"research"/"mind"/"ordering.json"
        probes = json.loads(corpus.read_text(encoding="utf-8"))
        self.report()
        self.check()
        frame = dict(refs=[self.a],entry={},timeZone="Asia/Shanghai")
        frame["resultCheck"] = mind_results.selected(self.b,frame)
        for question in probes["other"]:
            self.assertIsNone(mind_results.direct_order(frame,question),question)
        direct = [q for q in probes["orderOnly"] if mind_results.direct_order(frame,q)]
        self.assertTrue(direct)
        for question in direct:
            self.assertEqual(mind_results.direct_order(frame,question),"先更新事项进展，后勾选行动。")
            self.assertIsNone(mind_results.direct_order(dict(frame,fromMaterial=True),question))
        self.t.command("undoComplete",actionId=self.action)
        frame["resultCheck"] = mind_results.selected(self.b,frame)
        self.assertIsNone(mind_results.direct_order(frame,direct[0]))
        self.check()
        self.report(None)
        frame["resultCheck"] = mind_results.selected(self.b,frame)
        self.assertIsNone(mind_results.direct_order(frame,direct[0]))
