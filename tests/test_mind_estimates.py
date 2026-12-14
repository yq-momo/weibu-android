"""An estimate is a requested value, a saved value or a measurement. Never conflate them."""
import json
import unittest

import test_mind_dialog as ui
from chat_queue import submit,step,history
from reflection_skill import DISPLAY_TEXT, MODE
from service import uid


class OriginTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)

    def old(self,text,commands):
        # Old persisted chat, before the new validation. No migration or SQL row injection.
        t = self.t
        job = submit(t.db,dict(text=text,requestId=uid(),conversationId=uid()))["jobId"]
        self.assertTrue(step(t.db,lambda messages,tools:ui.propose(commands)))
        r = next(x for x in history(t.db)["messages"] if x["jobId"]==job)
        self.assertEqual(r["status"],"succeeded")
        return t.b.c.execute("SELECT id FROM actions ORDER BY rowid DESC LIMIT 1").fetchone()[0]

    def audit(self):
        p = ui.Provider(ui.base.call("finish_reflection",{"reply":"仅核对本周记录。"}))
        row = self.t.send(DISPLAY_TEXT,p,context={"entry":{"type":MODE}})
        data = json.loads(p.calls[0][0][-1]["content"])
        self.assertEqual(data["activity"],row["receipt"]["review"])
        self.assertFalse(self.t.b.pending_approvals())
        self.assertFalse(self.t.b.rows("SELECT * FROM personal_knowledge"))
        return row["receipt"]

    def test_one_value_is_checked_before_both_capture_transactions(self):
        t = self.t
        for k in range(2):
            name = ["归还充电器","收取海报"][k]
            text = "帮我记个待办，"+name+"，预计一刻钟，先不排时间。"
            wrong = ui.add(name,12) if k else ui.add(name,None)
            p = ui.Provider(ui.propose(wrong,text),ui.propose(ui.add(name,15),text))
            row = t.send(text,p,conversationId=uid())
            self.assertEqual(len(p.calls),2)
            self.assertEqual(row["receipt"]["cards"][0]["minutes"],15)
        text = "帮我记个待办，装订操作手册，预计用时20分钟。"
        body = dict(mandate="帮我记个待办",title="装订手册",step="装订操作手册",doneWhen="已订好",reason="按要求")
        p = ui.Provider(ui.base.call("record_task",body),ui.base.call("record_task",{**body,"minutes":20}))
        row = t.send(text,p,conversationId=uid())
        self.assertEqual(len(p.calls),2)
        self.assertEqual(row["receipt"]["cards"][0]["minutes"],20)
        self.assertEqual(len(t.b.rows("SELECT * FROM items")),3)

    def test_knowledge_fallback_preserves_its_terminal_punctuation(self):
        from mind_receipts import describe
        self.assertEqual(describe([dict(kind="knowledge",title="先实地测量。")],False),"先实地测量。")

    def test_legacy_mismatches_tell_entered_changed_and_unresolved_apart(self):
        t = self.t
        a = self.old("帮我记一件事，归还影印件，估时半小时。",ui.add("归还影印件",10))
        b = self.old("新增待办，整理停车券，预计15分钟。",ui.add("整理停车券",30))
        self.old("记下取布样，预计二十分钟。",ui.add("取布样",None))
        for step_id,minutes in ((a,30),(b,50)):
            t.command("editAction",actionId=step_id,minutes=minutes)
        r = self.audit()
        self.assertNotIn("trial",r)
        audit = r["review"]["estimateAudit"]
        self.assertEqual(audit["different"],3)
        self.assertEqual(audit["nowMatches"],1)
        self.assertEqual({x["title"]:(x["requested"],x["recorded"],x["last"]) for x in audit["examples"]},
                         {"归还影印件":(30,10,30),"整理停车券":(15,30,50),"取布样":(20,None,None)})
        self.assertEqual(t.b.one("actions",b)["estimated_minutes"],50)

    def test_literal_match_is_not_the_ais_own_estimate_or_elapsed_time(self):
        t = self.t
        for title in ("试印","取信"):
            step_id = self.old("帮我记一条，"+title+"，预计10分钟。",ui.add(title,10))
            t.command("editAction",actionId=step_id,minutes=20)
        report = self.audit()["review"]
        self.assertEqual(report["estimateAudit"]["matchesBeforeManual"],2)
        self.assertEqual(report["estimateAudit"]["different"],0)
        self.assertEqual(report["estimateChanges"]["longer"],2)
        self.assertNotIn("elapsed",report["estimateAudit"])

    def test_numbers_without_a_unique_estimate_role_do_not_incriminate_the_writer(self):
        from mind_time import stated_estimate
        for text in ("今天还空20分钟。","还有15分钟截止。","复核文案「预计40分钟送达」。",
                     "预计过20分钟出发","他说预计15分钟，帮我留个想法。","一开始预计20分钟或30分钟，但现在不确定。",
                     "估时不是20分钟","如果预计20分钟会怎样？","预计15分钟后车到","原来预计15分钟，先别设估时。",
                     "请建个工作坊任务，预计全程两小时，先拆出一个能试的开头。",
                     "预计15分钟，算了，改成半小时。","预计15分钟，但先不要填估时。",
                     "这个项目预计2小时。帮我先做第一步。","消息里是预计15分钟，先收下。",
                     "预计一小时多。","他说明天能到，预计30分钟，记下他要来。"):
            self.assertIsNone(stated_estimate(text),text)
        for text,value in (("我有40分钟，记一件事，预计一刻钟",15),("估时为半个小时。",30),
                           ("预计用时 １ 小时 ２０ 分钟",80),("记待办：寄校样。预计需要十五分钟。",15)):
            self.assertEqual(stated_estimate(text),value,text)
        cmds = ui.add("领票",15)
        cmds[1]["payload"]["actions"].append({"title":"验票","minutes":20})
        self.old("录入一整件事，预计35分钟。",cmds)
        self.old("今天还空半小时，请帮忙估一下。",ui.add("测量木料",15))
        self.assertNotIn("estimateAudit",self.audit()["review"])

    def test_round_trip_and_same_titles_do_not_create_net_edits_or_an_implicit_trial(self):
        t = self.t
        for cost,middle in ((20,10),(30,45)):
            ident = self.old(f"新增待办，把底片送去冲印，预计{cost}分钟。",ui.add("送洗底片",cost))
            for value in (middle,cost):
                t.command("editAction",actionId=ident,minutes=value)
        review = self.audit()
        self.assertNotIn("trial",review)
        report = review["review"]
        self.assertNotIn("estimateChanges",report)
        trail = report["estimateHistory"]
        self.assertEqual((trail["restored"],trail["count"]),(2,2))
        for entry in trail["examples"]:
            self.assertEqual(entry["requested"],entry["initial"])
            self.assertTrue(entry["restored"])
            self.assertEqual(entry["atEntry"],"送洗底片")
            a,b = entry["changes"]
            self.assertEqual(a["before"],b["after"])
            self.assertEqual(a["after"],b["before"])
            self.assertEqual(a["via"],b["via"])
        self.assertEqual([s["changes"][0]["after"] for s in trail["examples"]],[45,10])

    def test_mixed_sources_and_clearing_are_facts_only(self):
        t = self.t
        a = self.old("帮我录入，取干洗，预计15分钟。",ui.add("取干洗",15))
        t.send("取干洗改成20分钟",ui.propose([ui.command("editAction",actionId=a,minutes=20)],"改成20分钟"))
        t.command("editAction",actionId=a,minutes=30)
        b = self.old("帮我录入，清洗窗帘，预计20分钟。",ui.add("洗窗帘",20))
        t.command("editAction",actionId=b,minutes=None)
        t.command("editAction",actionId=b,minutes=35,title="拆洗整屋窗帘")
        info = self.audit()
        self.assertNotIn("trial",info)
        self.assertNotIn("estimateChanges",info["review"])
        items = info["review"]["estimateHistory"]["examples"]
        self.assertEqual([c["via"] for c in items[1]["changes"]],["对话","手动"])
        self.assertIsNone(items[0]["changes"][0]["after"])
        self.assertTrue(items[0]["descriptionChanged"])
        self.assertNotIn("拆洗整屋窗帘",str(items[0]))

    def test_edit_without_origin_in_window_never_supplies_a_user_quote(self):
        from mind_estimates import estimate_evidence
        from unittest.mock import patch
        t = self.t
        a = self.old("帮我记一件事，取回布样，预计25分钟。",ui.add("送回布样",25))
        c = t.b.c
        # Limit to the edit by filtering the query, not by changing the stored dates.
        stamp = c.execute("SELECT max(occurred_at) FROM change_log WHERE object_id=?",(a,)).fetchone()[0]
        import datetime as dt
        later = (dt.datetime.fromisoformat(stamp)+dt.timedelta(days=2)).isoformat()
        with patch("change_tracking.now",return_value=later),patch("business.now",return_value=later):
            t.command("editAction",actionId=a,minutes=45)
        _,audit,trail,_ = estimate_evidence(c,later,"9999-01-01")
        self.assertIsNone(audit)
        item, = trail["examples"]
        self.assertNotIn("initial",item)
        self.assertNotIn("requested",item)
        self.assertNotIn("atEntry",item)
        self.assertEqual(item["changes"],[{"before":25,"after":45,"via":"手动"}])

    def test_history_bound_counts_all_but_truncates_each_trail(self):
        t = self.t
        ident = self.old("记下取布样，预计10分钟。",ui.add("取布样",10))
        for value in (30,10,40,15,30,20,10):
            t.command("editAction",actionId=ident,minutes=value)
        entry, = self.audit()["review"]["estimateHistory"]["examples"]
        self.assertEqual(entry["edits"],7)
        self.assertTrue(entry["restored"])
        self.assertEqual([p["after"] for p in entry["changes"]],[40,15,30,20,10])

    def test_general_create_has_the_same_deadline_safeguard_as_record_task(self):
        import datetime as dt
        t = self.t
        later = (dt.date.fromisoformat(t.today)+dt.timedelta(days=5)).isoformat()
        text = "这个周末我想试试做面包。帮我建个任务，只把需要的材料抄出来，不查价格、不问别人、不排期。"
        wrong = ui.add("抄出需要的材料",None)
        wrong[0]["payload"]["dueAt"] = later
        right = ui.add("抄出需要的材料",None)
        p = ui.Provider(ui.propose(wrong,"帮我建个任务"),ui.propose(right,"帮我建个任务"))
        msg = t.send(text,p)
        self.assertNotIn("record_task",[tool["function"]["name"] for tool in p.calls[0][1]])
        self.assertEqual(len(p.calls),2)
        self.assertIsNone(msg["receipt"]["cards"][0]["due"])
        self.assertIsNone(t.b.rows("SELECT due_at FROM items")[0]["due_at"])
        tomorrow = str(dt.date.fromisoformat(t.today)+dt.timedelta(days=1))
        text = "新增一个任务，按我的方法开始清点库存，明天截止，别排期。"
        commands = ui.add("清点库存",None)
        commands[0]["payload"]["dueAt"] = tomorrow
        p = ui.Provider(ui.propose(commands,"新增一个任务"))
        msg = t.send(text,p)
        self.assertEqual(msg["receipt"]["cards"][0]["due"],tomorrow)
        self.assertEqual(len(p.calls),1)

    def test_availability_and_estimate_are_independent_on_targeted_review(self):
        from mind_time import stated_availability
        for s in ("还剩20分钟截止","我今天只有20分钟就到站","“我还剩20分钟”","他说明天只剩20分钟。",
                  "如果我今天还有20分钟","还剩15分钟，明天有空30分钟","还剩15分钟，车就到了。"):
            self.assertIsNone(stated_availability(s),s)
        for s,value in (("我今天只剩半小时，归档乐谱。",30),("我有40分钟，装订预计一刻钟。",40)):
            self.assertEqual(stated_availability(s),value)
        t = self.t
        a = self.old("我今天只剩半小时，记个待办，归档乐谱。",ui.add("归档乐谱",10))
        self.old("今天我只剩50分钟，记下取稿，预计一刻钟。",ui.add("取稿",15))
        t.command("editAction",actionId=a,minutes=18)
        self.assertNotIn("spokenTimes",self.audit()["review"])
        for name,available,estimate,recorded,last in (("归档乐谱",30,None,10,18),("取稿",50,15,15,15)):
            p = ui.Provider(ui.base.call("finish_reflection",{"reply":"核对原话。"}))
            row = t.send(f"当时录入「{name}」我给的数字是什么？",p,context={"entry":{"type":MODE}})
            info, = row["receipt"]["review"]["spokenTimes"]
            self.assertEqual(info,dict(title=name,available=available,explicitEstimate=estimate,
                                       recorded=recorded,last=last))
            self.assertNotIn("trial",row["receipt"])
