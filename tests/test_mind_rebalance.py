"""A smaller day is an explicit user decision. Compare complete groups, not actions."""
import datetime as dt
import json
import unittest
from unittest.mock import patch

import test_mind_dialog as ui
from mind_controls import save
from service import Conflict,uid


class SmallerDayTests(unittest.TestCase):
    def setUp(self):
        self.t = ui.DialogueTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.b = self.t.b
        self.today = self.t.today
        self.tomorrow = str(dt.date.fromisoformat(self.today)+dt.timedelta(days=1))

    def schedule(self,name,cost,*,base=False,due=None,lock=False,extra=None,day=None):
        t = self.t
        i = t.command("createItem",title=name,dueAt=due)["itemId"]
        actions = [dict(title=name,minutes=cost)]
        if extra:
            actions.append(dict(title="给"+name+"收尾",minutes=extra))
        ids = t.command("decompose",itemId=i,actions=actions)["actionIds"]
        u = t.command("schedule",day=day or self.today,actionIds=ids,baseline=base,
                      protection="core" if lock else "normal")["unitId"]
        return u,ids

    def day(self):
        a,_ = self.schedule("交手册",30,base=True,due=self.today)
        b,bs = self.schedule("取样书",10,extra=5)
        c,cs = self.schedule("选纸",10)
        self.t.setting("day",day=self.today,capacityMinutes=55,floorCount=1)
        self.assertNotIn("pressure",self.b.projection()["mind"])
        self.t.command("editAction",actionId=cs[0],minutes=20)
        return a,b,c,bs,cs

    def sample(self,day=None):
        return self.b.projection()["mind"]["pressure"][day or self.today]

    def request(self,pin,units,**kw):
        return dict(opId=uid(),expectedRevision=self.b.rev(),kind="reduceDay",
                    value={**dict(day=self.today,asOf=self.today,pin=pin,returnUnits=units),**kw})

    def test_after_a_manual_edit_offer_and_apply_only_the_deliberate_variant(self):
        a,b,c,bs,cs = self.day()
        rev = self.b.rev()
        view = self.sample()
        self.assertEqual(view["over"],10)
        self.assertEqual(view["capacity"],55)
        self.assertEqual([g["id"] for g in view["groups"]],[a,b,c])
        self.assertEqual(view["groups"][1]["titles"],["取样书","给取样书收尾"])
        self.assertTrue(view["groups"][0]["due"])
        self.assertEqual(view["choices"],[[b],[c],[a]])
        self.assertEqual(self.b.rev(),rev)
        self.assertEqual(len(self.b.live(self.today)),3)
        cmd = self.request([b],[c])
        result = save(self.b,cmd)
        self.assertEqual(result["revision"],rev+1)
        self.assertTrue(save(self.b,cmd)["duplicate"])
        self.assertEqual(self.b.rev(),rev+1)
        self.assertEqual([u["id"] for u in self.b.live(self.today)],[a,b])
        self.assertTrue(self.b.live(self.today)[0]["is_baseline"])
        for key in bs+cs:
            self.assertEqual(self.b.one("actions",key)["status"],"pending")
        self.assertNotIn("pressure",self.b.projection()["mind"])
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))
        self.assertFalse(self.b.rows("SELECT * FROM execution_events"))
        self.assertFalse(self.b.rows("SELECT * FROM ai_jobs"))
        choice = self.b.rows("SELECT * FROM decision_log WHERE summary='reduceDay'")
        self.assertEqual(len(choice),1)
        self.assertEqual(choice[0]["actor"],"user")
        self.assertEqual(json.loads(choice[0]["evidence_json"]),[{"type":"unit","id":b}])
        self.assertEqual(json.loads(choice[0]["affected_json"]),
                         [{"type":"day","id":self.today},{"type":"unit","id":c}])
        self.assertEqual(self.b.c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        self.assertFalse(self.b.c.execute("PRAGMA foreign_key_check").fetchall())

    def test_stale_snapshot_hidden_pins_extra_commands_and_expired_day(self):
        a,b,c,bs,cs = self.day()
        stale = self.request([],[b])
        for cmd in (self.request([],[a]),self.request([b],[b]),self.request([c,c],[b]),
                    self.request(["unseen"],[b]),self.request([],[b,b]),self.request([],[b,c]),
                    self.request([],[b],asOf=self.tomorrow),self.request([],[b],other="forged"),
                    self.request([a],[]),self.request([],[b],day=self.tomorrow)):
            with self.assertRaises((ValueError,Conflict)):
                save(self.b,cmd)
        self.t.command("editAction",actionId=bs[0],minutes=11)
        with self.assertRaises(Conflict):
            save(self.b,stale)
        self.b.set_permissions({**self.b.permissions(),"planning":"deny"},self.b.rev())
        self.assertNotIn("pressure",self.b.projection()["mind"])
        with self.assertRaises((Conflict,ValueError)):
            save(self.b,self.request([],[b]))
        self.assertEqual([u["id"] for u in self.b.live(self.today)],[a,b,c])

    def test_protected_started_completed_and_unknown(self):
        x,_ = self.schedule("备案",10,lock=True)
        y,ids = self.schedule("取样",10,extra=10)
        z,_ = self.schedule("备份",20)
        self.t.command("complete",actionId=ids[0])
        self.t.setting("day",day=self.today,capacityMinutes=30,floorCount=None)
        view = self.sample()
        self.assertEqual(view["over"],20)
        self.assertEqual(view["choices"],[[z]])
        self.assertTrue(view["groups"][0]["fixed"])
        self.assertTrue(view["groups"][1]["fixed"])
        with self.assertRaises((Conflict,ValueError)):
            save(self.b,self.request([],[x,y]))
        self.t.setting("day",day=self.today,capacityMinutes=29,floorCount=None)
        self.assertNotIn("pressure",self.b.projection()["mind"])
        self.schedule("未知时长",None,day=self.tomorrow)
        self.schedule("装订",20,day=self.tomorrow)
        self.t.setting("day",day=self.tomorrow,capacityMinutes=10,floorCount=None)
        self.assertNotIn("pressure",self.b.projection()["mind"])

    def test_fail_on_second_unit_rolls_back_first_and_audit(self):
        a,_ = self.schedule("一校",10)
        b,_ = self.schedule("二校",10)
        self.t.setting("day",day=self.today,capacityMinutes=0,floorCount=None)
        self.assertEqual(self.sample()["choices"],[[a,b]])
        cmd = self.request([],[a,b])
        normal = self.b.return_unit
        def fail(key,stamp):
            if key==b:
                raise ValueError("second group")
            return normal(key,stamp)
        with patch.object(self.b,"return_unit",fail), self.assertRaisesRegex(ValueError,"second group"):
            save(self.b,cmd)
        self.assertEqual(len(self.b.live(self.today)),2)
        self.assertEqual(self.b.rev(),cmd["expectedRevision"])
        self.assertFalse(self.b.rows("SELECT * FROM decision_log WHERE summary IN ('reduceDay','unschedule')"))
        save(self.b,cmd)
        self.assertFalse(self.b.live(self.today))

    def test_returned_group_is_not_refilled_when_there_is_room_again(self):
        a,b,c,bs,cs = self.day()
        save(self.b,self.request([b],[c]))
        self.t.setting("day",day=self.today,capacityMinutes=100,floorCount=1)
        free = self.t.ready("取快递",10)[1]
        provider = ui.Provider(ui.propose([],suggestPlanId="P1"))
        result = self.t.send("今天还有什么能排的？先试排一下。",provider,conversationId=uid())
        record = provider.record()
        self.assertEqual([s["id"] for s in record["optionalPlan"]["steps"]],[free])
        self.assertIn("退回",str(record["optionalPlan"]["warnings"]))
        self.assertEqual(record["returnedFrom"][0]["id"],cs[0])
        self.assertEqual([s["id"] for s in result["receipt"]["cards"]],[free])
        self.assertEqual(len(self.b.live(self.today)),2)
        # Raw model command, bypassing the preview, cannot silently negate the human decision.
        text = "帮我安排一下今天。"
        p = ui.Provider(ui.propose([ui.command("schedule",actionIds=cs,day=self.today)],text))
        row = self.t.send(text,p,conversationId=uid())
        self.assertTrue(row["approval"])
        self.assertEqual([u["id"] for u in self.b.live(self.today)],[a,b])
        self.b.resolve_approval(row["jobId"],False,self.b.rev())
        # Selecting it explicitly produces an ordinary preview of that exact action.
        p = ui.Provider(ui.propose([],suggestPlanId="P1"))
        row = self.t.send("这条还是想排回今天，先给我看看。",p,
                         refs=[{"type":"action","id":cs[0]}],conversationId=uid())
        self.assertEqual([s["id"] for s in row["receipt"]["cards"]],cs)
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))

    def test_only_last_real_unschedule_day_follows_the_action_not_its_name(self):
        back,ids = self.schedule("收样",15)
        self.t.command("unschedule",unitId=back)
        same = self.t.ready("收样",15)[1]
        self.t.command("editAction",actionId=ids[0],title="取样回来")
        p = ui.Provider(ui.propose([],suggestPlanId="P1"))
        row = self.t.send("今天再试排一下。",p,conversationId=uid())
        self.assertEqual([s["id"] for s in row["receipt"]["cards"]],[same])
        p = ui.Provider(ui.propose([],suggestPlanId="P1"))
        row = self.t.send("明天再试排一下。",p,conversationId=uid())
        self.assertCountEqual([s["id"] for s in row["receipt"]["cards"]],ids+[same])
        # A newer placement supersedes the earlier signal. Only its own day is held back.
        other = self.t.command("schedule",actionIds=ids,day=self.tomorrow)["unitId"]
        self.t.command("unschedule",unitId=other)
        p = ui.Provider(ui.propose([],suggestPlanId="P1"))
        row = self.t.send("今天还有什么可排的？",p,conversationId=uid())
        self.assertCountEqual([s["id"] for s in row["receipt"]["cards"]],ids+[same])

    def test_joint_placement_and_explicitly_reviewing_the_local_choice(self):
        from reflection_skill import DISPLAY_TEXT,MODE
        a,b,c,bs,cs = self.day()
        save(self.b,self.request([b],[c]))
        self.t.setting("day",day=self.today,capacityMinutes=90,floorCount=1)
        specs = [{"day":d,"availableMinutes":90} for d in (self.today,self.tomorrow)]
        p = ui.Provider(ui.base.call("preview_days",{"days":specs}),ui.propose([],suggestPlanId="W1"))
        row = self.t.send("把今明两天一起试排给我看看。",p,conversationId=uid())
        self.assertEqual([s["id"] for s in row["receipt"]["cards"]],cs)
        self.assertEqual([(d["day"],d["count"]) for d in row["receipt"]["suggestion"]["days"] if d["count"]],[(self.tomorrow,1)])
        self.assertFalse(self.b.live(self.tomorrow))
        p = ui.Provider(ui.base.call("finish_reflection",{"reply":"有一次，你自己选了要保留的组。"}))
        row = self.t.send(DISPLAY_TEXT,p,context={"entry":{"type":MODE}})
        self.assertEqual(row["receipt"]["review"]["dayChoices"],
                         {"applied":1,"adjusted":1,"returned":1})
        self.assertNotIn("trial",row["receipt"])
        self.assertFalse(self.b.rows("SELECT * FROM personal_knowledge"))

    def test_mentioned_exception_does_not_select_what_the_user_just_excluded(self):
        old,ids = self.schedule("校对图纸",15,base=True)
        self.t.command("unschedule",unitId=old)
        free = self.t.ready("核对借还记录",15)[1]
        for text,refs in (
                ("校对图纸今天先不排，其他的帮我试排。",[]),
                ("今天除了「校对图纸」以外都可以，怎么排？只给建议。",[]),
                ("前台同事说“把校对图纸放回今天”，我想先看看今天还能排什么。只给建议。",[]),
                ("这一步今天别放回来，别的有什么能排的？先给方案。",[dict(type="action",id=ids[0])])):
            p = ui.Provider(ui.propose([],suggestPlanId="P1"))
            row = self.t.send(text,p,refs=refs,conversationId=uid())
            r = p.record().get("optionalPlan",{})
            self.assertEqual([a["id"] for a in r.get("steps",[])],[free],text)
            self.assertEqual([a["id"] for a in row["receipt"]["cards"]],[free])
            self.assertFalse(self.b.live(self.today))
        for text in ("今天想把「校对图纸」排回去，帮我先看看。","校对图纸还是排到今天，先试排。"):
            p = ui.Provider(ui.propose([],suggestPlanId="P1"))
            row = self.t.send(text,p,conversationId=uid())
            self.assertEqual([a["id"] for a in row["receipt"]["cards"]],ids)
            self.assertFalse(self.b.live(self.today))

    def test_schedule_veto_follows_action_and_day_even_on_a_raw_proposal(self):
        _,a = self.t.ready("还画册",15)
        _,b = self.t.ready("取喷笔",15)
        text = "今天别把还画册排进来，剩下的帮我排进今天。"
        def command(ids,day):
            return ui.propose([ui.command("schedule",actionIds=ids,day=day)],text)
        p = ui.Provider(command([a,b],self.today),command([b],self.today))
        row = self.t.send(text,p,conversationId=uid())
        self.assertEqual(len(p.calls),2)
        self.assertIs(row["approval"],False)
        self.assertEqual([s["id"] for s in row["receipt"]["cards"]],[b])
        self.assertEqual(self.b.c.execute("SELECT action_id FROM plan_unit_actions WHERE active=1").fetchone()[0],b)
        text = "还画册今天先不排，帮我排到明天。"
        p = ui.Provider(command([a],self.tomorrow))
        row = self.t.send(text,p,conversationId=uid())
        self.assertEqual(len(p.calls),1)
        self.assertEqual(len(self.b.live(self.tomorrow)),1)

    def test_joint_search_can_use_tomorrow_but_cannot_revive_a_veto_today(self):
        _,a = self.t.ready("检查校样",15)
        specs = [{"day":d,"availableMinutes":30} for d in (self.today,self.tomorrow)]
        p = ui.Provider(ui.base.call("preview_days",{"days":specs,"priority":[a],"only":[a]}),
                        ui.propose([],suggestPlanId="W1"))
        row = self.t.send("检查校样今天先不排。今天和明天一起帮我试排，先不修改。",p,conversationId=uid())
        choices = row["receipt"]["suggestion"]["days"]
        self.assertEqual([(d["day"],d["count"]) for d in choices if d["count"]],[(self.tomorrow,1)])
        self.assertFalse(self.b.live(self.today) or self.b.live(self.tomorrow))

    def test_negative_scope_does_not_spread_to_a_second_name_in_the_same_sentence(self):
        _,a = self.t.ready("借展柜",10)
        _,b = self.t.ready("交押金",10)
        p = ui.Provider(ui.propose([],suggestPlanId="P1"))
        r = self.t.send("今天不排借展柜只排交押金，先试排。",p,conversationId=uid())
        self.assertEqual(p.record()["excludedByDay"],{self.today:[a]})
        self.assertEqual([s["id"] for s in r["receipt"]["cards"]],[b])

    def test_negative_applies_to_moving_an_existing_group_without_any_ready_pool(self):
        unit,_ = self.schedule("洗印底片",15)
        text = "洗印底片明天别排，先留在今天。"
        move = ui.command("moveUnit",unitId=unit,day=self.tomorrow)
        p = ui.Provider(ui.propose([move],"洗印底片明天"),ui.propose([]))
        self.t.send(text,p,conversationId=uid())
        self.assertEqual(len(p.calls),2)
        self.assertFalse(self.b.pending_approvals())
        self.assertEqual(self.b.live(self.today)[0]["id"],unit)
        self.assertFalse(self.b.live(self.tomorrow))

    def test_title_is_not_an_instruction_or_a_day(self):
        _,a = self.t.ready("别排今天的海报",15)
        text = "把「别排今天的海报」排进今天。"
        p = ui.Provider(ui.propose([ui.command("schedule",actionIds=[a],day=self.today)],text))
        self.t.send(text,p,conversationId=uid())
        self.assertEqual(len(p.calls),1)
        self.assertEqual(len(self.b.live(self.today)),1)


class CounterfactualTests(unittest.TestCase):
    def test_every_retention_set_matches_an_independent_all_subsets_solution(self):
        import itertools
        import random
        from mind_relief import _choices
        randomizer = random.Random(311)
        day = dt.date(2031,11,5)
        checked = 0
        for n in range(1,9):
            for variant in range(4):
                groups = []
                until = {}
                for i in range(n):
                    days = randomizer.choice([-1,0,1,2,3,8])
                    until[i] = days
                    groups.append(dict(unitId=i,baseline=i<n//3,minutes=randomizer.randint(1,50),
                                protection="core" if variant==1 and i%3==0 else randomizer.choice(["normal","flexible"]),
                                started=variant==2 and i%4==0,due=[str(day+dt.timedelta(days=days))]))
                total = sum(g["minutes"] for g in groups)
                short = randomizer.randint(1,total)
                def subsets():
                    for k in range(n+1):
                        yield from itertools.combinations(range(n),k)
                ranked = _choices(groups,day,"Asia/Shanghai",short)
                options = [tuple(g["unitId"] for g in collection) for _,collection in ranked]
                # Enumerate with no pruning. Minimise due, baseline, near, then ordinary
                # groups deferred, then number of moves and unnecessary minutes.
                candidates = []
                for s in subsets():
                    if any(groups[i]["started"] or groups[i]["protection"]=="core" for i in s):
                        continue
                    freed = sum(groups[i]["minutes"] for i in s)
                    if freed>=short:
                        cost = (sum(until[i]<=0 for i in s),sum(groups[i]["baseline"] for i in s),
                                sum(until[i]<=2 for i in s),sum(groups[i]["protection"]=="normal" for i in s),
                                len(s),freed-short,tuple(-i for i in reversed(s)))
                        candidates.append((cost,s))
                for pins in subsets():
                    kept = set(pins)
                    oracle = min((pair for pair in candidates if kept.isdisjoint(pair[1])),default=((),None))[1]
                    result = next((x for x in options if kept.isdisjoint(x)),None)
                    self.assertEqual(result,oracle,(n,variant,pins))
                    checked += 1
        self.assertEqual(checked,2040)
