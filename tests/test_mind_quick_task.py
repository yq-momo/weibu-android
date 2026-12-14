"""A manual task works from a clean install, with no chat or network dependency."""
import unittest

import test_mind_dialog as ui
from mind_controls import save
from service import Conflict, uid


class QuickTaskTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.day = self.t.today

    def request(self,**fields):
        return dict(kind="quickTask",value=dict(title="还图书",day=self.day,**fields),
                    opId=uid(),expectedRevision=self.b.rev())

    def count(self,table):
        return self.b.c.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]

    def test_one_user_operation_even_if_ai_denied_and_response_lost(self):
        self.b.set_permissions(dict.fromkeys(self.b.permissions(),"deny"),self.b.rev())
        self.t.setting("day",day=self.day,capacityMinutes=45,floorCount=1)
        req = self.request(minutes=15,note="二楼",completionCriterion="拿到回执")
        save(self.b,req)
        self.assertTrue(save(self.b,req)["duplicate"])
        self.assertEqual(self.b.rev(),req["expectedRevision"]+1)
        with self.assertRaises(Conflict):
            save(self.b,dict(req,value=dict(req["value"],minutes=30)))
        self.assertEqual(self.count("items"),1)
        a, = self.b.rows("SELECT * FROM actions")
        self.assertEqual((a["title"],a["estimated_minutes"],a["note"],a["completion_criterion"]),
                         ("还图书",15,"二楼","拿到回执"))
        u, = self.b.live(self.day)
        self.assertEqual(u["is_baseline"],1)
        self.assertEqual(self.b.unit(u["id"])["members"][0]["action_id"],a["id"])
        self.assertEqual(self.count("raw_inputs")+self.count("ai_jobs")+self.count("personal_knowledge"),0)
        self.assertEqual({(r["actor"],r["command"]) for r in self.b.rows(
            "SELECT actor,command FROM change_log WHERE operation_ref=?",(req["opId"],))},{("user","quickTask")})
        self.t.command("editAction",actionId=a["id"],minutes=10)
        self.t.command("complete",actionId=a["id"])
        self.assertFalse(self.b.next_decisions()["items"])
        self.t.command("undoComplete",actionId=a["id"])
        self.assertEqual(self.b.one("actions",a["id"])["status"],"pending")
        self.assertEqual(len(self.b.live(self.day)),1)

    def test_no_estimate_no_schedule_and_no_implicit_promotion_to_project(self):
        req = self.request()
        req["value"]["day"] = None
        save(self.b,req)
        self.assertFalse(self.b.live(self.day))
        a, = self.b.rows("SELECT * FROM actions")
        self.assertIsNone(a["estimated_minutes"])
        self.assertIsNone(self.b.one("items",a["item_id"])["due_at"])
        self.t.command("schedule",day=self.day,actionIds=[a["id"]])
        self.t.command("complete",actionId=a["id"])
        self.assertFalse(self.b.next_decisions()["items"])
        with self.assertRaises(ValueError):
            self.t.command("editItem",itemId=a["item_id"],outcome="阅读小组交接")
        self.assertFalse(self.b.next_decisions()["items"])
        self.assertFalse(self.b.state()["tasks"])
        public, = self.b.state()["actions"]
        self.assertIsNone(public["itemId"])
        self.assertTrue(public["standalone"])
        i,other = self.t.ready("还图书")
        self.t.command("complete",actionId=other)
        self.assertEqual({x["id"] for x in self.b.next_decisions()["items"]},{i})

    def test_no_extra_write_on_invalid_fields_stale_versions_or_full_day(self):
        req = self.request()
        for bad in ({"minutes":True},{"minutes":0},{"minutes":-1},{"minutes":2.5},
                    {"title":"  "},{"day":"2038-01-02"},{"itemId":"x"},{"dueAt":"2030-02-30"},
                    {"completionCriterion":[]},{"note":False},{"baseline":True}):
            with self.assertRaises((ValueError,Conflict)):
                save(self.b,dict(req,value=dict(req["value"],**bad)))
            self.assertEqual(self.count("items")+self.count("actions")+self.count("plan_units"),0)
        other = self.request()
        for pos in range(8):
            row = self.request()
            row["value"]["title"] += str(pos)
            save(self.b,row)
        with self.assertRaises(Conflict):
            save(self.b,other)
        with self.assertRaises((ValueError,Conflict)):
            save(self.b,self.request())
        self.assertEqual((self.count("items"),self.count("actions"),self.count("plan_units")),(8,8,8))
        row = self.request()
        row["value"]["day"] = None
        save(self.b,row)
        self.assertEqual((self.count("items"),self.count("actions"),self.count("plan_units")),(9,9,8))

    def test_model_cannot_use_manual_add(self):
        text = "帮我新建一个待办，还图书。"
        self.t.send(text,ui.propose([ui.command("quickTask",title="还图书",day=self.day)],text))
        self.assertEqual(self.count("items")+self.count("actions"),0)


if __name__=="__main__":
    unittest.main()
