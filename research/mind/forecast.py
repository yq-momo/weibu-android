"""Prequential synthetic stress test of the *estimate* shortcut, never elapsed time.

Keep every tested series independent of the estimator, then separately
violate that assumption by feeding accepted suggestions back into history.
No names, conversations, existing databases, trained weights or APIs.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from random import Random
from statistics import mean,median_high
import sys

from bench import HERE
from campaign import sha

SEED = 14431
N = 120
KINDS = ("stable","noisy","batch","switch","sparse","alternating","hidden","mixedDay","differentScale")


def streams(kind):
    """Generate observed new manual estimates before choosing any prediction."""
    for run in range(N):
        rng = Random(SEED*run + KINDS.index(kind))
        base = rng.choice([10,20,25,35,45,60])
        for i in range(28):
            day = i*7
            centre = base
            diff = rng.choice([-1,0,0,0,1])
            if kind=="noisy":
                diff = rng.choice([-8,-4,-2,0,3,6,10])
            if kind=="batch":
                # One editing session affects multiple separate actions.
                day = (i//4)*14
                centre += 10*(i//4%3)
            if kind=="mixedDay":
                day = (i//2)*7
                centre += 25*(1-i%2)
            if kind=="differentScale":
                centre = 12+run
                if i%3:
                    centre += (centre*(15+(run*13)%25))//100
            if kind=="switch" and i>=14:
                centre += 25
            if kind=="alternating":
                centre += 20*(i%2)
            if kind=="hidden":
                centre += 25*rng.randrange(2)
            if kind=="sparse":
                day = 41*i
            yield run,day,max(1,centre+diff)


def candidates(observed,today,consensus):
    all_rows = [x for d,x in observed if 0<=today-d<90]
    latest = list({d:x for d,x in observed if 0<=today-d<90}.items())[-5:]
    distinct = [x for _,x in latest]
    values = [x for d,x in observed if latest and d>=latest[0][0]]
    bounds = (min(values),max(values)) if values else None
    # Frozen historical rule. This comparator is never substituted for
    # the function imported from the candidate.
    old = None
    if len(distinct)>=3:
        mid = median_high(distinct)
        if max(distinct)-min(distinct)<=max(3,(mid+3)//4):
            old = mid
    # All methods are online. Only the decision before the next record counts.
    return {
        "last":all_rows[-1] if all_rows else None,
        "median":median_high(distinct) if distinct else None,
        "withoutDayLimit":consensus(all_rows[-5:]),
        "old":old,
        "lowerLimit":consensus(distinct),
        "shortcut":consensus(distinct,bounds),
    }


def assess(kind,consensus):
    scores = defaultdict(list)
    history = defaultdict(list)
    total = 0
    for run,day,target in streams(kind):
        total += 1
        for name,number in candidates(history[run],day,consensus).items():
            if number is not None:
                scores[name].append((abs(number-target),abs(number-target)>max(5,.25*target)))
        history[run].append((day,target))
    out = {}
    for name in candidates([],0,consensus):
        vals = scores[name]
        out[name] = dict(asked=total,offered=len(vals),coverage=round(len(vals)/total,4),
                         mae=round(mean(e for e,_ in vals),3) if vals else None,
                         misses=sum(bad for _,bad in vals),
                         risk=round(mean(bad for _,bad in vals),4) if vals else None)
    return out


def echoes(consensus):
    # Two counterfactual journals. Both have the same three independent
    # 20-minute estimates. After a hidden change every offered suggestion is
    # accepted; there is no further manual observation. This tests expiry,
    # not how often people would choose to accept a suggestion.
    outputs = []
    for reuse in (False,True):
        prior = [(0,20),(7,20),(14,20)]
        used = []
        for day in range(21,225,7):
            x = candidates(prior,day,consensus)["shortcut"]
            if x is not None:
                used.append(day)
                if reuse:
                    prior.append((day,x))
        outputs.append(dict(selfCredit=reuse,offers=len(used),last=used[-1],
                            stale=sum(d>=90 for d in used)))
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    sys.path.insert(0,str(HERE.parents[1]/"modules"))
    from mind_reference import consensus
    summary = {scenario:assess(scenario,consensus) for scenario in KINDS}
    feedback = echoes(consensus)
    assert feedback[0]["stale"]==0 and feedback[1]["stale"]>0
    assert summary["sparse"]["shortcut"]["offered"]==0
    assert summary["batch"]["withoutDayLimit"]["misses"]>summary["batch"]["shortcut"]["misses"]
    assert summary["mixedDay"]["shortcut"]["misses"]<summary["mixedDay"]["old"]["misses"]
    assert all(s["old"]["offered"]>=s["shortcut"]["offered"] for s in summary.values())
    info = dict(onlySynthetic=True,source=sha(HERE.parents[1]/"modules"/"mind_reference.py"),
                driver=sha(Path(__file__)),seed=SEED,runs=N,results=summary,echoes=feedback)
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(info,f,indent=2)
        f.write("\n")
    for case,s in summary.items():
        print(case,[(name,r["offered"],r["misses"]) for name,r in s.items()])
    print(feedback)


if __name__=="__main__":
    main()
