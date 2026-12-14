"""The user can request a proposed arrangement without granting any writes.

Examples include the actual tool sequence of a synthetic Luna counterexample.
Tests are independent of whether the provider honours the advertised schema.
"""
import unittest

import test_mind_dialog as ui
from service import uid


class PreviewBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.day = self.t.today
        self.action = self.t.ready("装订校样",15)[1]
        self.ref = dict(type="action",id=self.action)

    def assert_unchanged(self):
        self.assertFalse(self.b.live(self.day))
        self.assertFalse(self.b.pending_approvals())
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))

    def test_actual_selected_utterance_and_wrong_plan_id_become_only_a_preview(self):
        old = self.t.command("schedule",day=self.day,actionIds=[self.action],baseline=True)
        self.t.command("unschedule",unitId=old["unitId"])
        text = "这一步还是想放回今天，先试排一下。"
        p = ui.Provider(ui.base.call("preview_day",{"day":self.day,"only":[self.action],"floor":1}),
                        ui.propose([],text,reply="已经替你安排。",planId="P2"))
        result = self.t.send(text,p,refs=[self.ref])
        self.assert_unchanged()
        self.assertEqual(len(p.calls),2)
        self.assertEqual(result["receipt"]["suggestion"]["day"],self.day)
        self.assertEqual(result["receipt"]["cards"][0]["id"],self.action)
        self.assertNotIn("已经替你安排",result["reply"])
        self.assertEqual(self.b.c.execute("SELECT count(*) FROM plan_units").fetchone()[0],1)
        final = next(x["function"]["parameters"]["properties"] for x in p.calls[0][1]
                     if x["function"]["name"]=="apply_changes")
        self.assertNotIn("planId",final)
        self.assertNotIn("mandate",final)
        self.assertEqual(final["commands"]["maxItems"],0)

    def test_preview_variants_cannot_commit_an_equivalent_raw_schedule_either(self):
        for text in ("试排今天。","我想塞回今天，先排给我看看。","安排到今天的话，先给我看一版。",
                     "先做一版今天的方案，等我确认再排进去。","今天给我预排一下，点头后再执行。",
                     "这件重新排到今天会怎样？先让我看看。"):
            with self.subTest(text=text):
                cmd = ui.command("schedule",day=self.day,actionIds=[self.action])
                p = ui.Provider(ui.propose([cmd],text,reply="排好了。"))
                row = self.t.send(text,p,refs=[self.ref],conversationId=uid())
                self.assert_unchanged()
                self.assertEqual(row["receipt"]["suggestion"]["day"],self.day)
                self.assertEqual(len(p.calls),1)
                self.assertNotIn("排好了",row["reply"])

    def test_altered_draft_or_extra_command_cannot_gain_a_write(self):
        for text in ("今天怎么安排？先试排。","把这条试排到今天，可以吗？"):
            p = ui.Provider(ui.propose([ui.command("editAction",actionId=self.action,minutes=45)],text),
                            ui.propose([],suggestPlanId="P1"))
            r = self.t.send(text,p,refs=[self.ref],conversationId=uid())
            self.assertEqual(len(p.calls),2)
            self.assert_unchanged()
            self.assertEqual(self.b.one("actions",self.action)["estimated_minutes"],15)
            self.assertEqual(r["receipt"]["suggestion"]["day"],self.day)

    def test_a_separate_real_capture_can_survive_a_plan_repair(self):
        text = "帮我新增待办，取剪刀。另外，今天先试排看看。"
        capture = ui.add("取剪刀",None)
        p = ui.Provider(ui.propose(capture+[ui.command("schedule",day=self.day,actionIds=["a:0"])],text),
                        ui.propose(capture,"帮我新增待办"))
        self.t.send(text,p)
        self.assertEqual(len(p.calls),2)
        self.assert_unchanged()
        self.assertEqual([a["title"] for a in self.b.rows("SELECT title FROM actions ORDER BY rowid")],
                         ["装订校样","取剪刀"])

    def test_side_request_does_not_let_model_revise_or_extend_the_selected_item(self):
        i = self.b.one("actions",self.action)["item_id"]
        text = "新增待办，买纸。另外帮我试排今天。"
        for extra in (ui.command("editAction",actionId=self.action,minutes=35),
                      ui.command("decompose",itemId=i,actions=[{"title":"催印刷"}])):
            with self.subTest(extra=extra):
                p = ui.Provider(ui.propose(ui.add("买纸")+[extra],text))
                self.t.send(text,p,refs=[self.ref],conversationId=uid())
                self.assert_unchanged()
                self.assertEqual(self.b.one("actions",self.action)["estimated_minutes"],15)
                self.assertEqual(len(self.b.rows("SELECT * FROM actions")),1)
                self.assertEqual(len(p.calls),2)

    def test_trial_holds_even_when_an_old_creation_is_mentioned(self):
        for text in ("刚刚新增待办的那条，先试排今天。","等我确认再排。","帮我试着排今天的事。",
                     "先模拟一下排到今天的效果吧。","只想知道这条放在今天会怎样。"):
            with self.subTest(text=text):
                self.t.send(text,ui.propose([ui.command("editAction",actionId=self.action,minutes=35)],text),
                            refs=[self.ref],conversationId=uid())
                self.assert_unchanged()
                self.assertEqual(self.b.one("actions",self.action)["estimated_minutes"],15)

    def test_a_feasibility_check_followed_by_clear_assignment_remains_executable(self):
        text = "先看看今天的空档，能放下的就排到今天。"
        self.t.send(text,ui.propose([],text,planId="P1"),refs=[self.ref])
        self.assertEqual(len(self.b.live(self.day)),1)

    def test_new_explicit_adoption_after_a_preview_has_its_own_authority(self):
        self.t.send("今天试排。",ui.propose([],suggestPlanId="P1"))
        self.assert_unchanged()
        text = "就按刚才的试排安排吧。"
        self.t.send(text,ui.propose([],text,planId="previous"),refs=[self.ref])
        self.assertEqual(len(self.b.live(self.day)),1)

    def test_negating_the_preview_and_titles_do_not_block_an_actual_request(self):
        text = "不用试排了，帮我直接排进今天。"
        self.t.send(text,ui.propose([],text,planId="P1"),refs=[self.ref])
        self.assertEqual(len(self.b.live(self.day)),1)
        text = "新增待办「试排周末的节目」，预计10分钟。"
        self.t.send(text,ui.propose(ui.add("试排周末的节目",10),"新增待办"),conversationId=uid())
        self.assertEqual(len(self.b.rows("SELECT id FROM items")),2)
