"""Property tests of the pure allocator and the actual day-controls transaction."""
import datetime as dt
import itertools
import random
import unittest

import test_gateway_rc1 as base
from gateway import GatewayBusiness
from mind_controls import save
from mind_planner import _best, allocate, due_day
from mind_time import dates, durations
from service import Conflict


def frame(*pairs, used=0, cap=None, floor=None, scheduled=0, missing=0, calendar=0):
    today = "2031-11-05"
    pool = [{"id":str(i),"title":str(i),"due_at":due,"estimated_minutes":cost}
            for i,(cost,due) in enumerate(pairs)]
    info = {"day":today,"configuredCapacityMinutes":cap,"plannedKnownMinutes":scheduled,
            "remainingKnownMinutes":0, "remainingUnknownCount":missing,"calendarIncludingTentativeMinutes":calendar}
    plan = {"date":today,"units":[{"actionIds":[str(-i)]} for i in range(1,used+1)],
            "baselineActionIds":["-1"] if used else []}
    return {"today":today,"timeZone":"Asia/Shanghai", "floors":{} if floor is None else {today:floor},
            "current":{"planningFacts":{"dailyFacts":[info]},"settings":{},"plans":[plan],
                       "candidates":{"ready":pool,"truncated":{"ready":False}}}}


class SolverTests(unittest.TestCase):
    def test_dynamic_programming_matches_exhaustive_search(self):
        rng = random.Random(3401)
        for _ in range(215):
            slots = rng.randrange(9)
            budget = rng.randrange(181)
            items = [({"id":i,"estimated_minutes":rng.randrange(1,91)},
                      tuple(rng.randrange(5) for _ in range(4))) for i in range(rng.randrange(1,11))]

            def score(indices):
                cost = sum(items[i][0]["estimated_minutes"] for i in indices)
                utility = tuple(sum(items[i][1][k] for i in indices) for k in range(4))
                return (utility,-cost) if cost <= budget else ((-1,)*4,0)

            indices = [i["id"] for i in _best(items,slots,budget)]
            expected = max(score(choice) for n in range(slots+1)
                           for choice in itertools.combinations(range(len(items)),n))
            self.assertEqual(len(indices),len(set(indices)))
            self.assertLessEqual(len(indices),slots)
            self.assertEqual(score(indices),expected)
            self.assertEqual(indices,[i["id"] for i in _best(items,slots,budget)])

    def test_remaining_and_overall_budgets_intersect(self):
        f = frame((20,None),(30,None),(15,None),(None,None),used=1,scheduled=25,cap=60,floor=2)
        a = allocate(f,f["today"],available=35)
        self.assertEqual((a.minutes,a.floor,a.unknown,a.outside),(35,1,0,2))
        self.assertEqual([x["payload"]["baseline"] for x in a.commands()],[True,False])
        self.assertEqual(allocate(f,f["today"],available=15).minutes,15)
        self.assertTrue(any("未估时" in s for s in a.warnings))
        self.assertEqual(a.summary(),"本次可用 35 分钟，预计用 35 分钟，还剩 0 分钟")
        self.assertIn("还剩 3 分钟",allocate(f,f["today"],available=18).summary())

    def test_conversational_budget_reserves_unfinished_work_only(self):
        f = frame((15,None),(30,None),(5,None),used=1,scheduled=60)
        info = f["current"]["planningFacts"]["dailyFacts"][0]
        info["remainingKnownMinutes"] = 15
        plan = allocate(f,f["today"],available=20)
        self.assertEqual((plan.minutes,plan.limit),(5,5))
        self.assertEqual(allocate(f,f["today"],available=20,additional=True).minutes,20)
        self.assertFalse(allocate(f,f["today"],available=10).picked)
        info["remainingUnknownCount"] = 1
        self.assertFalse(allocate(f,f["today"],available=20).picked)

    def test_unknown_and_zero_never_borrow_time(self):
        for f in (frame((15,None),cap=0),frame((None,None),cap=30),
                  frame((10,None),cap=30,missing=1),frame((10,None),cap=35,scheduled=50)):
            self.assertFalse(allocate(f,f["today"]).picked)
        f = frame((5,None),(10,None),(20,None),floor=0)
        self.assertFalse(allocate(f,f["today"]).floor)
        self.assertFalse(allocate(f,f["today"],available=0).picked)

    def test_ready_due_today_beats_more_nonurgent_work(self):
        f = frame((40,"2031-11-05"),(10,None),(10,None),(10,None))
        a = allocate(f,f["today"],available=40,priority=["1","2","3"])
        self.assertEqual([x["id"] for x in a.picked],["0"])
        self.assertEqual(a.floor,1)
        self.assertEqual(allocate(f,f["today"],only=["3"],available=10).minutes,10)
        self.assertEqual(len(allocate(f,f["today"],excluded=["0"],light=True).picked),1)

    def test_calendar_is_not_an_inferred_capacity_or_an_action(self):
        f = frame((20,None),(20,None),calendar=600)
        plan = allocate(f,f["today"])
        self.assertIsNone(plan.limit)
        self.assertEqual(len(plan.picked),1)
        self.assertIn("600",plan.warnings[0])
        self.assertFalse(allocate(frame((1,None),used=8),f["today"],available=100).picked)

    def test_original_timezone_and_fullwidth_duration(self):
        f = {"inputRecordedAt":"2030-04-07T19:00:00+00:00","timeZone":"Asia/Shanghai"}
        self.assertEqual(dates("明天和下周二",f),[("明天","2030-04-09"),("下周二","2030-04-16")])
        self.assertEqual(durations("上次是３０分钟，这次半个小时再加一刻钟。"),[30,30,15])
        self.assertEqual(due_day("2030-04-07T19:00:00Z","Asia/Shanghai"),dt.date(2030,4,8))


class DayControlsTests(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.b = GatewayBusiness(self.db)
        self.addCleanup(self.b.c.close)
        self.day = self.b.today()

    def put(self,floor=None,cap=None,**extra):
        return save(self.b,{"kind":"day","opId":"update-"+str(self.b.rev()),"expectedRevision":self.b.rev(),
            "value":{"day":self.day,"floorCount":floor,"capacityMinutes":cap},**extra})

    def command(self,kind,**payload):
        return self.b.command(kind,payload,"op-"+str(self.b.rev()),self.b.rev())

    def schedule(self,n=1):
        item = self.command("createItem",title="交回申请表")["itemId"]
        ids = self.command("decompose", itemId=item,actions=[{"title":str(i)} for i in range(n)])["actionIds"]
        unit = self.command("schedule",actionIds=ids,day=self.day)["unitId"]
        return unit,ids

    def test_empty_day_goal_owns_future_prefix_even_with_zero(self):
        self.put(0,0)
        self.assertEqual(self.b.projection()["mind"]["days"],
                         [{"day":self.day,"capacityMinutes":0,"floorCount":0}])
        self.schedule(2)
        self.assertFalse(self.b.live(self.day)[0]["is_baseline"])
        self.put(2,50)
        self.schedule()
        self.schedule()
        self.assertEqual([u["is_baseline"] for u in self.b.live(self.day)],[1,1,0])
        self.put(None,None)
        self.assertEqual(self.b.projection()["mind"]["days"],[])
        self.assertEqual([u["is_baseline"] for u in self.b.live(self.day)],[1,1,0])

    def test_replay_conflict_validation_and_recovery(self):
        rev = self.b.rev()
        self.put(1,45)
        args = {"opId":"update-"+str(rev),"expectedRevision":rev}
        self.assertTrue(self.put(1,45,**args)["duplicate"])
        with self.assertRaises(Conflict):
            self.put(2,45,**args)
        with self.assertRaises(Conflict):
            self.put(2,45,expectedRevision=rev)
        for invalid in (True,3.5,9,-1,"1"):
            with self.assertRaises(ValueError):
                self.put(invalid)
        self.assertEqual(self.b.rev(),rev+1)
        self.assertFalse(self.b.c.execute("PRAGMA foreign_key_check").fetchall())

    def test_partial_and_finished_work_cannot_lose_credit(self):
        self.put(1,90)
        unit,ids = self.schedule(2)
        for ident in ids:
            self.command("complete",actionId=ident)
            before = self.b.rev()
            with self.assertRaises(Conflict):
                self.put(0,30)
            self.assertEqual(before,self.b.rev())
            self.assertEqual(self.b.unit(unit)["is_baseline"],1)
            self.assertEqual(self.b.projection()["mind"]["days"][0]["capacityMinutes"],90)

    def test_manual_reorder_updates_saved_target_preserving_limit(self):
        self.put(1,40)
        unit,_ = self.schedule()
        self.command("reorderPlan",day=self.day,unitIds=[unit],baselineCount=0)
        self.assertEqual(self.b.projection()["mind"]["days"],
                         [{"day":self.day,"capacityMinutes":40,"floorCount":0}])


class ReductionTests(unittest.TestCase):
    def group(self,i,minutes,*,due=None,baseline=False,protect="normal",started=False):
        return {"unitId":str(i),"position":i+1,"protection":protect,"baseline":baseline,"started":started,
                "minutes":minutes or 0,"unknown":int(minutes is None),"due":[due] if due else [],
                "actionIds":[str(i)],"titles":["组"+str(i)]}

    def test_minimal_disruption_and_priority(self):
        from mind_relief import fit
        day = "2031-11-05"
        groups = [self.group(0,20,due=day),self.group(1,20,baseline=True),
                  self.group(2,20),self.group(3,20,protect="flexible")]
        for n,expected in ((60,["3"]),(40,["2","3"]),(20,["1","2","3"]),(0,["0","1","2","3"])):
            row = fit(groups,day,"Asia/Shanghai",n)
            self.assertEqual([g["unitId"] for g in row["returnWhole"]],expected)
            self.assertEqual(row["affectsDueToday"],not n)
            self.assertEqual(row["keepKnownMinutes"],n)
        result = fit([self.group(0,None)],day,"Asia/Shanghai",240)
        self.assertEqual(result["status"],"unknown")
        self.assertNotIn("returnWhole",result)

    def test_feasibility_and_minimality_on_random_days(self):
        from mind_relief import fit
        rng = random.Random(44151)
        for _ in range(420):
            groups = [self.group(i,rng.randint(1,80),protect=rng.choice(["core","flexible","normal"]),
                        started=rng.choice([False,False,False,True])) for i in range(rng.randrange(1,9))]
            fixed = {g["unitId"] for g in groups if g["started"] or g["protection"]=="core"}
            total = sum(g["minutes"] for g in groups)
            budget = rng.randint(0,total+1)
            row = fit(groups,"2031-11-05","Asia/Shanghai",budget)
            if row["status"]=="blocked":
                self.assertGreater(sum(g["minutes"] for g in groups if g["unitId"] in fixed),budget)
                self.assertNotIn("returnWhole",row)
            elif row["status"]=="fits":
                self.assertLessEqual(total,budget)
            else:
                returned = {g["unitId"] for g in row["returnWhole"]}
                self.assertTrue(returned.isdisjoint(fixed))
                kept = sum(g["minutes"] for g in groups if g["unitId"] not in returned)
                self.assertLessEqual(kept,budget)
                self.assertTrue(all(kept+g["minutes"]>budget for g in groups if g["unitId"] in returned))
