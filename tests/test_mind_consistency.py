"""Check the same facts at the form, authorization and actual write boundary."""
import datetime as dt
import unittest

import test_mind_dialog as ui
from mind_time import timing_requirements


class ConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.t=ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b=self.t.b
        self.project,self.a=self.t.ready("装订蓝图",35)
        self.refs=[{"type":"action","id":self.a}]
        self.due=(dt.date.fromisoformat(self.t.today)+dt.timedelta(days=2)).isoformat()

    def test_related_edits_honor_both_explicit_timing_assignments(self):
        text="只更正这两处，所属事项截止改到后天，行动预计改为一刻钟。"
        edits=[ui.command("editItem",itemId=self.project,dueAt=self.due),
               ui.command("editAction",actionId=self.a,minutes=15)]
        def attempt(commands):
            p=ui.Provider(ui.propose(commands,text))
            r=self.t.send(text,p,refs=self.refs)
            self.assertFalse(r["approval"])
            return p
        for commands in (edits[:1],edits[1:],edits+[ui.command("editAction",actionId=self.a,note="额外")],
                         [edits[0],ui.command("editAction",actionId=self.a,minutes=10)]):
            attempt(commands)
            self.assertIsNone(self.b.one("items",self.project)["due_at"])
            self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],35)
        p=attempt(edits)
        self.assertEqual(len(p.calls),1)
        self.assertEqual(self.b.one("items",self.project)["due_at"],self.due)
        self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],15)

    def test_quoted_estimate_is_not_a_requested_change(self):
        frame={"inputRecordedAt":self.t.today+"T08:00:00+08:00","timeZone":"Asia/Shanghai"}
        text="标题只改为《预计改为一刻钟》，不要改时长。"
        self.assertFalse(timing_requirements(text,frame))
        text="只把所属事项的截止改到后天。预计还要15分钟，不改估时。"
        row=self.t.send(text,ui.propose([ui.command("editItem",itemId=self.project,dueAt=self.due),
                                       ui.command("editAction",actionId=self.a,minutes=15)],text),refs=self.refs)
        self.assertFalse(row["approval"])
        self.assertIsNone(self.b.one("items",self.project)["due_at"])
        self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],35)

        row=self.t.send(text,ui.propose([ui.command("editItem",itemId=self.project,dueAt=self.due)],text),refs=self.refs)
        self.assertFalse(row["approval"])
        self.assertEqual(self.b.one("items",self.project)["due_at"],self.due)
        self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],35)

    def test_field_veto_is_not_a_global_write_grant_or_a_quoted_instruction(self):
        from mind_limits import protected_fields
        self.assertEqual(protected_fields("备注和标题都别动，预计用时保持不变。"),
                         {"title","note","minutes"})
        self.assertEqual(protected_fields("不需要调整行动的截止日期，别重写完成标准。"),
                         {"dueAt","completionCriterion"})
        self.assertFalse(protected_fields("把标题改成《备注和估时都别动》。"))
        self.assertFalse(protected_fields("别改成这个，标题另说。"))

    def test_review_can_show_selected_card_but_never_unselected_or_write(self):
        _,other=self.t.ready("不相关的待办",25)
        def ask(ids):
            p=ui.Provider(ui.propose([],reply="",showIds=ids))
            r=self.t.send("只查这条行动的预计时长。",p,refs=self.refs,
                          context={"entry":{"type":"review","kind":"period"}})
            self.assertFalse(r["approval"])
            self.assertFalse(r.get("appliedKinds"))
            return r,p
        bad,_=ask([other])
        self.assertNotIn("不相关",str(bad))
        self.assertFalse((bad.get("receipt") or {}).get("cards"))
        good,p=ask([self.a])
        self.assertEqual(len(p.calls),1)
        self.assertIn("35 分钟",good["reply"])
        card,=good["receipt"]["cards"]
        self.assertEqual(card["id"],self.a)
        self.assertEqual(card["minutes"],35)

    def test_empty_no_effect_gets_one_read_only_recovery(self):
        text="这次先看蓝图底部的字，只对本次有效，别改任务。"
        blank=ui.base.call("apply_changes",dict(commands=[],reason="仅供内部核对",reply=""))
        p=ui.Provider(blank,ui.propose([],reply="这次先看底部的小字。"))
        row=self.t.send(text,p,refs=self.refs)
        self.assertEqual(len(p.calls),2)
        only,=p.calls[1][1]
        self.assertEqual(only["function"]["parameters"]["properties"]["commands"]["maxItems"],0)
        self.assertIn("这次先看底部",row["reply"])
        self.assertNotIn("仅供内部",row["reply"])
        self.assertFalse(row.get("appliedKinds"))
        p=ui.Provider(blank,ui.propose([ui.command("editAction",actionId=self.a,minutes=10)],text))
        row=self.t.send(text,p,refs=self.refs)
        self.assertEqual(len(p.calls),2)
        self.assertEqual(self.b.one("actions",self.a)["estimated_minutes"],35)
        self.assertFalse(row.get("appliedKinds"))
        self.assertFalse(row["approval"])
        self.assertIn("完整",row["reply"])
        p=ui.Provider(blank,blank,ui.propose([],reply="多余答复"))
        row=self.t.send(text,p,refs=self.refs)
        self.assertEqual(len(p.calls),2)
        self.assertNotIn("仅供内部",row["reply"])
        self.assertNotIn("多余",row["reply"])

    def test_prospective_finish_is_not_an_activity_query(self):
        blank = ui.propose([],reply="")
        for text in ("今天能一次做完吗？只分析，不动安排。",
                     "按这个速度，今天大概能完成几步？",
                     "假如我今天点了完成，明天还能接着做吗？",
                     "估一下今天可以勾掉几项，不动计划。",
                     "给我一句今天能用的完成标准，不改行动。",
                     "如果今天做完，再从明天排下一条，可以吗？只聊聊。",
                     "今天想把标题改成《昨天勾过几次》，你怎么看？"):
            model=ui.Provider(blank,ui.propose([],reply="只讨论可行性。"))
            row=self.t.send(text,model,refs=self.refs)
            self.assertNotIn("periodSummary",model.record(),text)
            self.assertNotIn("review",row.get("receipt") or {},text)
            self.assertIn("只讨论可行性",row["reply"])
            self.assertFalse(row.get("appliedKinds"))
        check=ui.Provider(blank)
        row=self.t.send("今天这一步完成过几次？",check,refs=self.refs)
        self.assertEqual(check.record()["periodSummary"]["actionId"],self.a)
        self.assertEqual(row["receipt"]["review"]["checks"],0)
        self.assertIn("勾选",row["reply"])
        query=ui.Provider(blank)
        self.t.send("能帮我查下今天勾选了几次吗？",query,refs=self.refs)
        self.assertEqual(query.record()["periodSummary"]["actionId"],self.a)
        mixed=ui.Provider(ui.propose([],reply="这次没查到记录。"))
        self.t.send("今天我勾过几次？接下来还能完成几步？",mixed,refs=self.refs)
        self.assertEqual(mixed.record()["periodSummary"]["actionId"],self.a)

    def test_missing_public_caption_uses_only_matching_planner_evidence(self):
        _,other=self.t.ready("过一遍清样")
        refs=[{"type":"action","id":other}]
        question="今天只空出二十分钟。这条能做完再安排，没把握就放着。"
        plan=ui.base.call("preview_day",dict(day=self.t.today,only=[other],availableMinutes=20))
        blank=ui.base.call("apply_changes",dict(commands=[],reason="错误的内部说法，已经排好",reply=""))
        p=ui.Provider(plan,blank)
        row=self.t.send(question,p,refs=refs)
        self.assertEqual(len(p.calls),2)
        self.assertNotIn("periodSummary",p.record())
        self.assertIn("预计用时",row["reply"])
        self.assertNotIn("内部",row["reply"])
        self.assertNotIn("勾选",row["reply"])
        self.assertNotIn("review",row.get("receipt") or {})
        self.assertFalse(row.get("appliedKinds"))
        self.assertFalse(row["approval"])
        self.assertEqual(self.b.live(self.t.today),[])
        # The provider checked another action. The selected one has an estimate.
        good=ui.propose([],reply="预估时间较长，今天先不安排。")
        p=ui.Provider(plan,blank,good)
        row=self.t.send(question,p,refs=self.refs)
        self.assertEqual(len(p.calls),3)
        self.assertIn("预估时间较长",row["reply"])
        self.assertNotIn("预计用时",row["reply"])
        self.assertEqual(self.b.live(self.t.today),[])
        # A non-empty answer supersedes the missing-estimate fallback.
        p=ui.Provider(plan,ui.propose([],reply="保留待办，等你估好时间。"))
        row=self.t.send(question,p,refs=refs)
        self.assertIn("保留待办",row["reply"])
        self.assertEqual(self.b.live(self.t.today),[])
