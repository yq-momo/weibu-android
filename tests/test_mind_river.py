"""First-class single actions and thread-bound decisions, synthetic queue and files only."""
import datetime as dt
import json
import unittest

import test_mind_dialog as ui
import test_chat_parcels as files
from chat_queue import history, submit
from service import uid


class RiverTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.day = self.t.today
        self.next = str(dt.date.fromisoformat(self.day)+dt.timedelta(days=1))

    def single(self,name="取回雨伞"):
        return self.t.command("createSingleAction",title=name)["actionId"]

    def test_one_tap_date_no_item_and_no_cross_thread(self):
        text = "帮我加个待办，明天就得取回雨伞。不排时间。"
        body = dict(title="取回雨伞",step="取回雨伞",standalone=True,doneWhen="取到雨伞",
                    dueAt=self.next,reason="按要求记录",mandate="帮我加个待办")
        p = ui.Provider(ui.base.call("record_task",body))
        row = self.t.send(text,p,conversationId="one")
        self.assertEqual(len(p.calls),1)
        self.assertFalse(self.b.state()["tasks"])
        a, = self.b.state()["actions"]
        self.assertTrue(a["standalone"])
        self.assertIsNone(a["actionDueAt"])
        receipt = row["receipt"]
        self.assertEqual(receipt["changes"],["createSingleAction"])
        self.assertTrue(receipt["cards"][0]["standalone"])
        choice = receipt["dateChoice"]
        self.assertIsNone(choice["itemId"])
        self.assertNotIn("所属事项",choice["draft"])
        action = a["id"]
        owner = self.b.one("actions",action)["item_id"]
        self.assertNotIn(owner,json.dumps(row))
        self.assertEqual(history(self.t.db,"two")["messages"],[])
        control = ui.Provider(ui.propose([]))
        self.t.send(choice["draft"],control,conversationId="one",
                    context={"useDraft":{"jobId":row["jobId"],"kind":"deadline"}},
                    refs=[{"type":"action","id":action}])
        self.assertFalse(control.calls)
        self.assertEqual(self.b.state()["actions"][0]["actionDueAt"],self.next)
        self.assertFalse(self.b.live(self.next))
        self.assertFalse(self.b.next_decisions()["items"])
        self.t.command("complete",actionId=action)
        self.assertFalse(self.b.next_decisions()["items"])
        self.t.command("undoComplete",actionId=action)
        self.assertEqual(self.b.state()["actions"][0]["actionDueAt"],self.next)

    def test_creation_schedule_alias_and_same_day_goal(self):
        self.t.setting("day",day=self.day,floorCount=1,capacityMinutes=20)
        text = "帮我加个待办，取回雨伞，预计 15 分钟，排到今天。"
        commands = [ui.command("createSingleAction","new",title="取回雨伞",minutes=15),
                    ui.command("schedule",day=self.day,actionIds=["new"])]
        row = self.t.send(text,ui.propose(commands,text,reply=""))
        self.assertEqual(row["receipt"]["changes"],["createSingleAction","schedule"])
        self.assertNotIn("item",row["appliedKinds"])
        self.assertFalse(self.b.projection()["tasks"])
        u, = self.b.live(self.day)
        self.assertTrue(u["is_baseline"])
        self.assertEqual(self.b.unit(u["id"])["members"][0]["action_id"],row["receipt"]["cards"][0]["id"])
        self.assertFalse(self.b.c.execute("PRAGMA foreign_key_check").fetchall())

    def test_direct_day_edit_and_quoted_dual_correction_are_scoped(self):
        a,other = self.single(),self.single("查看馆藏")
        item,child = self.t.ready("取回雨伞")
        with self.assertRaises(ValueError):
            self.t.command("editAction",actionId=child,minutes=300,dueAt=self.next)
        self.assertIsNone(self.b.one("items",item)["due_at"])
        self.assertIsNone(self.b.one("actions",child)["estimated_minutes"])
        self.t.command("editAction",actionId=a,dueAt=self.day)
        text = "这条的截止日改到明天，估时改为 20 分钟。"
        proposal = [ui.command("editAction",actionId=a,dueAt=self.next,minutes=20)]
        model = ui.Provider(ui.propose(proposal,text,reply=""))
        ref = [{"type":"action","id":a,"date":self.day}]
        row = self.t.send(text,model,refs=ref)
        self.assertEqual(len(model.calls),1)
        for ident in (a,other):
            self.assertNotIn(self.b.one("actions",ident)["item_id"],json.dumps(model.calls))
        self.assertEqual(row["receipt"]["changes"],["editAction"])
        data = self.b.query("action",id=a)["records"][0]
        self.assertEqual((data["actionDueAt"],data["estimated_minutes"]),(self.next,20))
        self.assertIsNone(self.b.query("action",id=other)["records"][0]["actionDueAt"])
        bad = [ui.command("editAction",actionId=other,minutes=8)]
        self.t.send("只把这条估时改成 8 分钟",ui.propose(bad,"只把这条估时改成 8 分钟"),refs=ref)
        self.assertIsNone(self.b.one("actions",other)["estimated_minutes"])
        self.assertFalse(self.b.pending_approvals())
        self.t.command("editAction",actionId=a,dueAt=None)
        self.assertIsNone(self.b.query("action",id=a)["records"][0]["actionDueAt"])

    def test_denied_or_rejected_add_never_leaves_a_hidden_owner(self):
        text = "帮我新增一个待办，取回雨伞。"
        proposal = ui.propose([ui.command("createSingleAction",title="取回雨伞")],text)
        for mode in ("deny","confirm"):
            self.b.set_permissions(dict(self.b.permissions(),intake=mode),self.b.rev())
            self.t.send(text,proposal)
            if mode=="confirm":
                review, = self.b.pending_approvals()
                self.b.resolve_approval(review["id"],False,self.b.rev())
            self.assertFalse(self.b.pending_approvals())
            self.assertFalse(self.b.rows("SELECT * FROM items"))
            self.assertFalse(self.b.state()["actions"])

    def test_raw_file_keeps_native_format_and_approval_at_mind_boundary(self):
        text = "帮我记一条待办，核对资料里的渡口。"
        parts = [files.note,files.pixel,files.pdf]
        proposal = ui.propose([ui.command("createSingleAction",title="核对渡口")],text)
        provider = ui.Provider(proposal)
        row = self.t.send(text,provider,attachments=parts,conversationId="file")
        self.assertEqual(len(provider.calls),1)
        sent = provider.calls[0][0][-1]["content"]
        self.assertEqual(sent[0]["text"],text)
        self.assertIn("两处渡口",sent[1]["text"])
        self.assertEqual([part["type"] for part in sent if part["type"]!="text"],["image_url","file"])
        self.assertNotIn("record_task",[t["function"]["name"] for t in provider.calls[0][1]])
        self.assertTrue(row["approval"])
        self.assertFalse(self.b.rows("SELECT id FROM items"))
        self.assertFalse(self.b.pending_approvals("main"))
        self.assertNotIn("base64",json.dumps(row))
        proposal, = self.b.pending_approvals("file")
        self.b.resolve_approval(proposal["id"],True,self.b.rev())
        self.assertEqual(len(self.b.state()["actions"]),1)
        self.assertFalse(self.b.state()["tasks"])
        self.assertFalse(history(self.t.db,"main")["messages"])
        nxt = ui.Provider(ui.propose([]))
        self.t.send("接下来呢",nxt,conversationId="file")
        self.assertNotIn("两处渡口",json.dumps(nxt.calls,ensure_ascii=False))
        self.assertNotIn(files.pixel["base64"],json.dumps(nxt.calls))

    def test_reordering_optional_slots_or_adjusting_minutes_does_not_replace_goal(self):
        self.t.setting("day",day=self.day,floorCount=1,capacityMinutes=60)
        units = []
        for title in ("基本行动","可选甲","可选乙"):
            units.append(self.t.command("schedule",day=self.day,actionIds=[self.single(title)])["unitId"])
        self.t.command("unschedule",unitId=units[0])
        order = units[1:][::-1]
        self.t.command("reorderPlan",day=self.day,unitIds=order,baselineCount=0)
        self.assertEqual(self.b.projection()["mind"]["days"][0]["floorCount"],1)
        self.t.setting("day",day=self.day,floorCount=1,capacityMinutes=40)
        self.assertEqual([u["is_baseline"] for u in self.b.live(self.day)],[0,0])
        self.t.command("reorderPlan",day=self.day,unitIds=order,baselineCount=2)
        self.assertEqual(self.b.projection()["mind"]["days"][0]["floorCount"],2)
        self.assertEqual([u["is_baseline"] for u in self.b.live(self.day)],[1,1])

    def test_no_file_bypass_or_mixed_envelope(self):
        for key,value in (("material",dict(kind="text",text="资料")),
                          ("useDraft",dict(kind="first",jobId="x"))):
            with self.assertRaises(ValueError):
                submit(self.t.db,dict(text="好",attachments=[files.note],requestId=uid(),context={key:value}))
        self.assertFalse(self.b.rows("SELECT id FROM raw_inputs"))
        self.assertFalse(self.b.rows("SELECT * FROM chat_parcels"))
        text = "帮我新增一个待办，核对材料。"
        proposal = ui.propose([ui.command("createSingleAction",title="核对材料")],text)
        self.t.send(text,proposal,context={"entry":{"type":"discuss"}},attachments=[files.note])
        self.assertFalse(self.b.state()["actions"])
        self.assertFalse(self.b.pending_approvals())


if __name__=="__main__":
    unittest.main()
