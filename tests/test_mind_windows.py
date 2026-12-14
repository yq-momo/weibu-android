"""Compare window placement with a second, deliberately exhaustive solver."""
from itertools import product
import random
import unittest

from test_mind_planner import frame
from mind_planner import allocate
from mind_windows import stated


def at_day(*pairs,now="09:00:00",busy=(),**kw):
    f = frame(*pairs,**kw)
    f["inputRecordedAt"] = f["asOfStamp"] = f["today"]+"T"+now+"+08:00"
    f["current"]["planningFacts"]["calendarEvents"] = [
        {"starts_at":f["today"]+"T"+a+"+08:00","ends_at":f["today"]+"T"+b+"+08:00",
         "status":status} for a,b,status in busy]
    return f


class WindowTests(unittest.TestCase):
    def test_only_a_single_offer_by_the_user(self):
        f = at_day()
        for text in ("今天 14:00 到 15:00 有空","今天下午两点到三点有空",
                     "今天可用时间是 14：00 — 15：00","今天14点到15点能工作",
                     "今天我只在 14:00-15:00 有空", "今天14:00到15:00我有空",
                     "今天 14:00-15:00 我才有时间"):
            self.assertEqual(stated(f,text).gaps,((840,900),),text)
        for text in ("这周我可能有空","今天我没空，14:00-15:00 上课",
                     "今天本来说 14:00 到 15:00 有空，取消了",
                     "小林说“今天14:00到15:00有空”", "今天14:00到16:00有空，明天也能做",
                     "今天 14:64 到 16:00 有空","今天25点到27点有空","今天16点到14点有空",
                     "今天 9:00 到 10:00 有空，14:00 到 16:00 有空",
                     "今天 13:00 到 14:00 有课，我 15:00 有空",
                     "小林今天14:00到15:00有空","今天场地14点到15点有空",
                     "今天14:00到15:00我有空吗","今天14点到15点有空吗","今天14点到15点有空的是同事",
                     "群里通知今天14点到15点有空，别当我的时间"):
            self.assertIsNone(stated(f,text),text)

    def test_busy_union_rounds_conservatively_and_includes_tentative(self):
        f = at_day((20,None),(19,None),(None,None),busy=[
            ("14:19:30","14:30","confirmed"),("14:28","14:40:20","tentative"),
            ("14:20","14:25","confirmed"),("14:41","15:00","cancelled")])
        w = stated(f,"今天下午两点到三点有空")
        self.assertEqual((w.total,w.longest,w.tentative),(38,19,True))
        plan = allocate(f,f["today"],window=w)
        self.assertEqual([a["id"] for a in plan.picked],["1"])
        self.assertEqual(plan.timeline["spans"],["14:00–14:19"])
        self.assertTrue(any("未估时" in s for s in plan.warnings))
        self.assertTrue(any("暂定" in s for s in plan.warnings))

    def test_over_and_clip_after_delayed_processing(self):
        f = at_day((20,None),now="12:10:01")
        w = stated(f,"今天12点到12点半有空")
        self.assertEqual(w.gaps,((731,750),))
        self.assertFalse(allocate(f,f["today"],window=w).picked)
        w = stated(f,"今天上午十点到十一点有空")
        self.assertTrue(w.facts()["elapsed"])
        self.assertFalse(allocate(f,f["today"],window=w).picked)
        with self.assertRaises(ValueError):
            allocate(f,f["today"],window=w,additional=True)

    def test_date_line_and_daylight_savings(self):
        f = at_day()
        f["timeZone"] = "America/New_York"
        f["today"] = "2031-11-02"
        f["current"]["planningFacts"]["dailyFacts"][0]["day"] = f["today"]
        f["inputRecordedAt"] = f["asOfStamp"] = f["today"]+"T00:04:00-04:00"
        self.assertIsNone(stated(f,"今天00:10到03:30有空"))
        self.assertIsNone(stated(f,"今天01:10到01:30有空"))
        self.assertEqual(stated(f,"今天14:00到14:30有空").total,30)

    def test_earlier_deadline_in_second_gap_short_step_in_first(self):
        f = at_day((35,"2031-11-05"),(15,None),busy=[("14:15","14:40","confirmed")])
        w = stated(f,"今天14:00至15:15有空")
        plan = allocate(f,f["today"],window=w)
        self.assertEqual([a["id"] for a in plan.picked],["1","0"])
        self.assertEqual(plan.timeline,{"spans":["14:00–14:15","14:40–15:15"],
                                        "startsAt":"2031-11-05T14:00:00+08:00"})
        self.assertTrue(all(c["type"]=="schedule" for c in plan.commands()))
        self.assertEqual([p["payload"]["baseline"] for p in plan.commands()],[True,False])

    def test_preserve_original_work_and_honor_clock_deadlines(self):
        f = at_day((20,None),(25,"2031-11-05T14:29:00+08:00"),(15,None),cap=35,scheduled=15,used=1)
        f["current"]["planningFacts"]["dailyFacts"][0]["remainingKnownMinutes"]=15
        group = {"minutes":15,"unknown":0,"due":[],"actionIds":["x"]}
        f["scheduled"] = {f["today"]:[group]}
        w = stated(f,"今天14点到16点有空")
        plan = allocate(f,f["today"],window=w)
        self.assertEqual(plan.limit,20)
        self.assertEqual(plan.timeline["spans"],["14:15–14:30"])
        group["unknown"] = 1
        self.assertFalse(allocate(f,f["today"],window=w).picked)
        group.update(unknown=0,minutes=14,due=["2031-11-05T14:05:00+08:00"])
        self.assertFalse(allocate(f,f["today"],window=w).picked)

    def test_random_against_independent_enumeration(self):
        rng = random.Random(821)
        f = at_day(busy=[("14:15","14:30","confirmed"),("14:50","15:00","confirmed")])
        w = stated(f,"今天14:00到15:25有空")
        for _ in range(120):
            candidates = [({"id":str(i),"estimated_minutes":rng.choice([5,10,15,20,25]),"due_at":None},
                           (rng.randrange(2),1,1,rng.randrange(3))) for i in range(rng.randint(1,6))]
            slots,budget = rng.randint(1,4),rng.randint(1,60)
            def utility(ids):
                return tuple(sum(candidates[i][1][j] for i in ids) for j in range(4))+(
                    -sum(candidates[i][0]["estimated_minutes"] for i in ids),)
            best = utility([])
            for destinations in product(range(4),repeat=len(candidates)):
                ids = [i for i,k in enumerate(destinations) if k]
                if len(ids)>slots:
                    continue
                spent = [sum(candidates[i][0]["estimated_minutes"] for i in ids if destinations[i]==g)
                         for g in range(1,4)]
                if sum(spent)<=budget and all(n<=c for n,c in zip(spent,[15,20,25])):
                    best = max(best,utility(ids))
            picked,path,_ = w.pack(candidates,slots,budget)
            real = [int(a["id"]) for a in picked]
            self.assertEqual(utility(real),best)
            self.assertEqual(len(real),len(set(real)))
            occupied = set()
            for n,place in zip(real,path["spans"] if path else []):
                a,b = (int(t[:2])*60+int(t[-2:]) for t in place.split("–"))
                self.assertEqual(b-a,candidates[n][0]["estimated_minutes"])
                self.assertTrue(any(x<=a<b<=y for x,y in w.gaps))
                self.assertFalse(occupied.intersection(range(a,b)))
                occupied.update(range(a,b))
