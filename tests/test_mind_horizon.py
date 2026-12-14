"""Check the joint planner against independent enumeration and real queue transactions."""
from datetime import date, timedelta
from itertools import product
import random
import unittest

from test_mind_planner import frame
from mind_horizon import _search, coordinate
from mind_planner import allocate, Room


def setup_days(f, *caps):
    days = []
    cur = f["current"]
    target = cur["planningFacts"]["dailyFacts"]
    for j,cap in enumerate(caps):
        d = (date.fromisoformat(f["today"])+timedelta(days=j)).isoformat()
        days.append({"day":d})
        if not j:
            target[0]["configuredCapacityMinutes"]=cap
        else:
            target.append(dict(target[0],day=d,configuredCapacityMinutes=cap))
    return days


class HorizonTests(unittest.TestCase):
    def test_compare_two_days_to_avoid_a_greedy_miss(self):
        f = frame((25,"2031-11-06"),(15,"2031-11-06"),(20,"2031-11-06"))
        days = setup_days(f,40,20)
        today = allocate(f,days[0]["day"])
        tomorrow = allocate(f,days[1]["day"],excluded=[a["id"] for a in today.picked])
        self.assertEqual([today.minutes,tomorrow.minutes],[35,0])
        joint = coordinate(f,days)
        self.assertEqual([row.minutes for row in joint.days],[40,20])
        self.assertEqual(len(joint.commands()),3)
        self.assertEqual(len({a["id"] for a in joint.picked}),3)
        self.assertFalse(joint.limited)

    def test_days_remain_feasible_on_partial_search(self):
        f = frame(*[(i+1,None) for i in range(80)],(None,None))
        days = setup_days(f,100,75,20)
        f["floors"] = {r["day"]:i for i,r in enumerate(days)}
        plan = coordinate(f,days)
        self.assertTrue(plan.limited)
        self.assertIn("待估时","".join(plan.warnings))
        self.assertEqual(len({a["id"] for a in plan.picked}),len(plan.picked))
        for j,row in enumerate(plan.days):
            self.assertLessEqual(len(row.picked),3)
            self.assertLessEqual(row.minutes,row.limit)
            self.assertEqual(row.floor,min(j,len(row.picked)))

    def test_window_constraints_deadline_and_unknown_time(self):
        f = frame((20,"2031-11-05"),(15,"2031-11-06"),(8,None),(None,None))
        days = setup_days(f,0,30,None)
        f["current"]["planningFacts"]["dailyFacts"][1]["remainingUnknownCount"] = 1
        joint = coordinate(f,days)
        self.assertEqual([[a["id"] for a in row.picked] for row in joint.days],[[],[],["2"]])
        self.assertTrue(any("未设置可用时间" in s for s in joint.warnings))
        self.assertTrue(any("2 项" in s and "到期" in s for s in joint.warnings))
        self.assertEqual([a["id"] for a in coordinate(f,days,only=["0","2"]).picked],["2"])
        for bad in [days[:1],days[::-1],days+[days[0]],[days[0],days[0]],
                    [days[0],dict(days[1],availableMinutes=True)]]:
            with self.assertRaises(ValueError):
                coordinate(f,bad)
        for only in ([],["0","0"],["404"]):
            with self.assertRaises(ValueError):
                coordinate(f,days,only=only)

    def test_exact_frontier_beats_or_ties_every_small_assignment(self):
        rng = random.Random(5507)
        for _ in range(140):
            nd = rng.choice([2,3])
            rooms = [Room(rng.randrange(1,4),rng.randrange(0,25),0,0,rng.choice([0,1,2,None]),())
                     for j in range(nd)]
            work = [({"estimated_minutes":rng.randrange(1,14)},
                     list(range(rng.randrange(1,nd+1))),rng.randrange(4),rng.randrange(3))
                    for i in range(rng.randrange(1,7))]
            (actual,path),limited = _search(rooms,work,frontier=10000)
            self.assertFalse(limited)
            self.assertEqual(len(path),len(set(i for i,j in path)))
            best = (0,)*8
            for choice in product(*[[-1]+eligible for _,eligible,_,_ in work]):
                counts = [choice.count(j) for j in range(nd)]
                minutes = [sum(work[i][0]["estimated_minutes"] for i,k in enumerate(choice) if k==j)
                           for j in range(nd)]
                if any(counts[j]>r.slots or minutes[j]>r.minutes for j,r in enumerate(rooms)):
                    continue
                ids = [i for i,d in enumerate(choice) if d>=0]
                floors = [min(n,1 if room.goal is None else room.goal) for n,room in zip(counts,rooms)]
                quality = (sum(bool(work[i][2]) for i in ids),sum(work[i][2] for i in ids),
                           sum(v for v,r in zip(floors,rooms) if r.goal is not None),
                           sum(work[i][3] for i in ids),len(ids),sum(floors),
                           -sum(choice[i] for i in ids),-sum(minutes))
                best = max(quality,best)
            self.assertEqual(actual,best)
