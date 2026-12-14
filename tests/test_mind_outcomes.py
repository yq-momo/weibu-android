"""Follow only accepted plan-button transactions, never inferred satisfaction."""
import datetime as dt
import json
import unittest

import test_mind_dialog as ui
from service import uid, now


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        self.t = t = ui.DialogueTests()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.db = t.b.c
        self.today = dt.date.fromisoformat(t.today)
        self.begin = (dt.datetime.fromisoformat(now())-dt.timedelta(minutes=5)).isoformat()
        self.items = [t.ready(title,12)[1] for title in ("校对附录","清点展签","打电话给排版师")]
        t.setting("day",day=t.today,capacityMinutes=48,floorCount=1)

    def day(self,offset):
        return str(self.today+dt.timedelta(days=offset))

    def accepted(self,kind="suggestion"):
        t = self.t
        preview = t.send("先看看今天怎么排",ui.propose([],suggestPlanId="P1"))
        ids = [r["id"] for r in preview["receipt"]["cards"]]
        self.assertEqual(len(ids),3)
        choice = t.accept(preview) if kind=="suggestion" else t.quick_choice(preview,kind,ids[:1])
        result = t.send(model=ui.Provider(),**choice)
        self.assertEqual(result["status"],"succeeded")
        return ids

    def report(self):
        from mind_outcomes import accepted_plans
        return accepted_plans(self.db,self.begin,now())

    def unit(self,a):
        row = self.db.execute("""SELECT u.id FROM plan_unit_actions m JOIN plan_units u ON m.unit_id=u.id
            WHERE m.action_id=? AND m.active=1 AND u.status='scheduled'""",(a,)).fetchone()
        return row[0]

    def test_moves_are_linked_by_membership_and_undo_not_identical_words(self):
        t = self.t
        a,b,c = self.accepted()
        t.command("complete",actionId=a)
        for day in (1,2):
            t.command("moveUnit",unitId=self.unit(b),day=self.day(day))
        t.command("complete",actionId=b)
        # This is a new decision, unrelated even though the action ID is identical.
        t.command("unschedule",unitId=self.unit(c))
        t.command("schedule",day=self.day(1),actionIds=[c])
        t.command("complete",actionId=c)
        report = self.report()
        self.assertEqual((report["selections"],report["placements"]),(1,3))
        self.assertEqual((report["checked"],report["moved"],report["checkedAfterMove"],
                          report["withdrawn"],report["open"]),(1,1,1,1,0))
        self.assertEqual(sum(v.get("moves",0) for v in report["examples"]),2)
        self.assertEqual(next(v["lastDay"] for v in report["examples"] if v.get("moves")),self.day(2))
        t.command("undoComplete",actionId=b)
        self.assertEqual(self.report()["checkedAfterMove"],0)
        t.command("undoComplete",actionId=a)
        self.assertEqual((self.report()["checked"],self.report()["open"]),(0,1))
        # Selection time and mark time have different meanings.
        from mind_outcomes import accepted_plans
        self.assertIsNone(accepted_plans(self.db,"2090-01-01T00:00:00+08:00","2090-01-02T00:00:00+08:00"))

    def test_scoped_question_and_weekly_reflection_have_the_same_evidence(self):
        from reflection_skill import MODE, DISPLAY_TEXT
        t = self.t
        a,b,c = self.accepted("first")
        old = t.b.one("actions",a)["title"]
        t.command("editAction",actionId=a,title="临时新标题")
        t.command("schedule",day=t.today,actionIds=[b])
        t.command("complete",actionId=b)
        r = self.report()
        self.assertEqual((r["placements"],r["checked"],r["open"]),(1,0,1))
        self.assertEqual(r["examples"][0]["title"],old)
        p = ui.Provider(ui.propose([],reply="点选的一项还没有勾选记录。"))
        q = t.send("这周我点选的试排后来怎么样？只核对记录。",p,conversationId=uid())
        self.assertEqual(p.record()["acceptedPlans"]["examples"],r["examples"])
        self.assertEqual(q["receipt"]["acceptedPlans"]["examples"],r["examples"])
        p = ui.Provider(ui.base.call("finish_reflection",{"reply":"点选的一项还没有勾选记录。"}))
        q = t.send(DISPLAY_TEXT,p,context={"entry":{"type":MODE}})
        data = json.loads(p.calls[0][0][-1]["content"])
        self.assertEqual(q["receipt"]["review"]["acceptedPlans"],data["activity"]["acceptedPlans"])
        self.assertEqual(data["activity"]["acceptedPlans"]["placements"],1)
        self.assertEqual(data["activity"]["acceptedPlans"]["checked"],0)
        p = ui.Provider(ui.propose([],reply="可以先整理材料。"))
        t.send("旅途中还可以做什么？",p,conversationId=uid())
        self.assertNotIn("acceptedPlans",p.record())
        self.assertFalse(t.b.rows("SELECT * FROM personal_knowledge"))

    def test_last_selection_does_not_include_older_choices_or_a_later_preview(self):
        t = self.t
        a,b,c = self.accepted("first")
        t.command("complete",actionId=a)
        t.ready("补录运单",9)
        second = t.send("今天先试排",ui.propose([],suggestPlanId="P1"))
        ident = second["receipt"]["cards"][0]["id"]
        t.send(model=ui.Provider(),**t.quick_choice(second,"first",[ident]))
        t.send("再试排一次看看",ui.propose([],suggestPlanId="P1"))
        p = ui.Provider(ui.propose([],reply="最近点选的一项还没有勾选。"))
        t.send("上次采纳的试排后来怎样了？只核对。",p,conversationId=uid())
        data = p.record()["acceptedPlans"]
        self.assertEqual((data["selections"],data["placements"],data["checked"],data["open"]),(1,1,0,1))
        self.assertEqual(data["start"],data["through"])
        self.assertEqual(data["examples"][0]["title"],t.b.one("actions",ident)["title"])
        self.assertEqual(self.report()["selections"],2)

    def test_no_credit_for_plain_schedule_preview_or_declined_proposals(self):
        t = self.t
        t.send("先看看今天怎么排",ui.propose([],suggestPlanId="P1"))
        self.assertIsNone(self.report())
        t.b.set_permissions({**t.b.permissions(),"planning":"confirm"},t.b.rev())
        preview = t.send("看看今天先排什么",ui.propose([],suggestPlanId="P1"))
        pending = t.send(**t.accept(preview),model=ui.Provider())
        self.assertTrue(pending["approval"])
        self.assertIsNone(self.report())
        t.b.resolve_approval(pending["jobId"],False,t.b.rev())
        t.command("schedule",day=t.today,actionIds=self.items[:1])
        self.assertIsNone(self.report())

    def test_approved_selection_with_same_title_and_later_manual_return_is_not_double_counted(self):
        t = self.t
        for a in self.items:
            t.command("editAction",actionId=a,title="核对日期")
        t.b.set_permissions({**t.b.permissions(),"planning":"confirm"},t.b.rev())
        preview = t.send("想看看今天怎么排",ui.propose([],suggestPlanId="P1"))
        pending = t.send(model=ui.Provider(),**t.accept(preview))
        self.assertTrue(pending["approval"])
        t.b.resolve_approval(pending["jobId"],True,t.b.rev())
        a,b,c = self.items
        t.command("complete",actionId=a)
        t.command("unschedule",unitId=self.unit(b))
        r = self.report()
        self.assertEqual((r["placements"],r["checked"],r["withdrawn"],r["open"]),(3,1,1,1))
        self.assertFalse(r["limited"])
