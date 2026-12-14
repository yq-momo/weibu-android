"""A proposal may quote the user's whole message and still contain extra edits."""
import datetime as dt
import unittest

import test_mind_dialog as ui
from mind_time import timing_requirements
from service import uid


class EditEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.item,self.a = self.t.ready("核对日版的袖标",15)
        self.refs = [dict(type="action",id=self.a)]
        self.tomorrow = (dt.date.fromisoformat(self.b.today())+dt.timedelta(days=1)).isoformat()

    def edit(self,**values):
        return ui.command("editAction",actionId=self.a,**values)

    def parent(self,**values):
        return ui.command("editItem",itemId=self.item,**values)

    def send(self,text,*batches):
        p = ui.Provider(*(ui.propose(batch,text) for batch in batches))
        row = self.t.send(text,p,refs=self.refs,conversationId=uid())
        return row,len(p.calls)

    def test_no_only_keyword_every_value_needs_evidence_or_review(self):
        text = "它改成25分钟。"
        good = self.edit(minutes=25)
        for bad in ([self.edit(minutes=25,title="小事")],[self.edit(minutes=25,title="25分钟")],
                    [good,self.parent(outcome="完成")],[good,self.parent(progress="25分钟")],
                    [good,self.parent(dueAt=self.tomorrow)],
                    [good,ui.command("decompose",itemId=self.item,actions=[{"title":"确认发货"}])],
                    [good,ui.command("schedule",actionIds=[self.a],day=self.tomorrow)]):
            with self.subTest(bad=bad):
                row,calls = self.send(text,bad,bad)
                self.assertEqual(calls,2)
                self.assertFalse(self.b.pending_approvals())
                self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],15)
                self.assertEqual(self.b.one("actions",self.a)["title"],"核对日版的袖标")
                item = self.b.one("items",self.item)
                self.assertIsNone(item["outcome"])
                self.assertIsNone(item["progress"])
                self.assertIsNone(item["due_at"])
                self.assertEqual(len(self.b.rows("SELECT * FROM actions")),1)
                self.assertFalse(self.b.rows("SELECT * FROM plan_units"))
        _,calls = self.send(text,[self.edit(minutes=40)],[good])
        self.assertEqual(calls,2)
        self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],25)

    def test_quoted_message_is_the_note_not_a_second_command(self):
        note = "记得把截止改到明天，估时调整为40分钟"
        text = "把备注写成「"+note+"」。"
        self.assertFalse(timing_requirements(text,dict(inputRecordedAt="2030-01-01T12:00:00+08:00",timeZone="Asia/Shanghai")))
        _,calls = self.send(text,[self.edit(note=note,minutes=40)],[self.edit(note=note)])
        self.assertEqual(calls,2)
        self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],15)
        self.assertEqual(self.b.one("actions",self.a)["note"],note)
        self.assertIsNone(self.b.one("items",self.item)["due_at"])

    def test_two_explicit_values_must_arrive_together_but_unrelated_negatives_are_ignored(self):
        text = "更新备注为「样张」，完成标准写成「两款均有签字」。"
        good = self.edit(note="样张",completionCriterion="两款均有签字")
        _,calls = self.send(text,[self.edit(completionCriterion="两款均有签字")],[good])
        self.assertEqual(calls,2)
        self.assertEqual(self.b.one("actions",self.a)["note"],"样张")
        self.assertEqual(self.b.one("actions",self.a)["completion_criterion"],"两款均有签字")
        _,calls = self.send("不要把名称改为「样张」，预估用时设为一刻钟。",[self.edit(minutes=15)])
        self.assertEqual(calls,1)
        self.assertFalse(self.b.pending_approvals())

    def test_preserve_precision_and_distinguish_parent_title(self):
        exact = self.parent(dueAt=self.tomorrow)
        _,calls = self.send("所属事项改到明天截止。",[self.parent(dueAt=self.tomorrow+"T23:59:00+08:00")],[exact])
        self.assertEqual(calls,2)
        self.assertEqual(self.b.one("items",self.item)["due_at"],self.tomorrow)
        name = "样品照片"
        _,calls = self.send("把所属事项的标题改成「样品照片」。",[self.edit(title=name)],[self.parent(title=name)])
        self.assertEqual(calls,2)
        self.assertEqual(self.b.one("items",self.item)["title"],name)
        self.assertNotEqual(self.b.one("actions",self.a)["title"],name)

    def test_generated_replacement_can_be_inspected_and_accepted(self):
        title = "检查袖标"
        row,calls = self.send("帮我精简一下这个标题。",[self.edit(title=title)])
        self.assertEqual(calls,1)
        self.assertNotEqual(self.b.one("actions",self.a)["title"],title)
        proposal, = self.b.pending_approvals()
        self.assertEqual(proposal["changes"][0]["before"]["title"],"核对日版的袖标")
        self.assertEqual(proposal["changes"][0]["payload"]["title"],title)
        self.b.resolve_approval(row["jobId"],True,self.b.rev())
        self.assertEqual(self.b.one("actions",self.a)["title"],title)

    def test_direct_combined_edit_and_schedule_remain_single_turn(self):
        self.send("这步估时改为一刻钟，顺便排到明天。",[self.edit(minutes=15),
                   ui.command("schedule",actionIds=[self.a],day=self.tomorrow)])
        self.assertEqual(len(self.b.live(self.tomorrow)),1)
        self.assertFalse(self.b.pending_approvals())
