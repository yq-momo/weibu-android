"""Counterfactual selection on already generated synthetic cards.

Freeze decisions before reveal. Only compares feasible step / criterion text.
Changing an alternative could alter a real transaction or rationale, so an
offline win cannot be counted as an executed product win.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random

from campaign import sha
from decision_round import ARMS
from round_score import binding,checked
import train_ranker as rank

METHODS = ("first","rule",*rank.VARIANTS,"oracle")


def make_predictions(trials,model):
    learned = json.loads(model.read_text(encoding="utf-8"))
    if learned["source"]!=rank.fingerprints():
        raise ValueError("training files have changed")
    models = {k:(rank.load(k),learned["models"][k]["coeff"]) for k in rank.VARIANTS}
    groups = defaultdict(dict)
    for r in checked(trials):
        groups[str(r["trial"])+"-"+r["id"]][r["arm"]] = r
    tests = []
    for key,group in groups.items():
        row = group["rank"]
        options = row["features"].get("options",[]) if not row["errors"] else []
        def choose(cards):
            if not cards:
                return {name:None for name in models}
            return {name:max(cards,key=lambda arm:rank.evaluate(pairs,coeff,
                            (row["input"],*cards[arm]))) for name,(pairs,coeff) in models.items()}
        # A selector in the one-call branch cannot create proposals, recover
        # a failed commit or replace a step the user already specified.
        feasible = {}
        if len(options)==2:
            for i,o in enumerate(options):
                if o["access"]=="ready":
                    arm = "rank" if row["features"]["chosen"]==i else "other"
                    feasible[arm] = (o["step"],o["doneWhen"])
        if not feasible:
            feasible = {"rank":("","")}
        if "rank" not in feasible:
            raise ValueError("executed an infeasible candidate")
        first = next(iter(feasible))
        pair = {"first":first,"rule":"rank",**choose(feasible)}
        # Diagnostic upper bound only. Selecting across four independent
        # inferences is substantially more expensive than a single call.
        pool = {}
        for arm in ARMS:
            r = group[arm]
            if r["errors"]:
                continue
            card, = r["receipt"]["cards"]
            pool[arm] = (card["title"],card["criterion"])
        tests.append(dict(id=key,case=row["id"],transfer=row["transfer"],
                          compared=len(feasible)==2,candidates=list(feasible),one=pair,
                          failed=[a for a in ARMS if group[a]["errors"]],pool=list(pool),
                          many=choose(pool)))
    return dict(study=sha(trials),learner=sha(model),script=sha(Path(__file__)),decisions=tests)


def paired(pairs):
    # Resample independent scenarios as clusters, keeping repetitions together.
    rng = random.Random(817)
    means = [sum(g)/len(g) for g in pairs.values()]
    if not means:
        return {}
    draws = sorted(sum(rng.choices(means,k=len(means)))/len(means) for _ in range(4000))
    return {"cases":len(means),"ahead":sum(m>0 for m in means),"behind":sum(m<0 for m in means),
            "delta":round(sum(means)/len(means),4),"interval":[round(draws[i],4) for i in (99,3899)]}


def summarise(rows,grades,pooled=False):
    keys = (*ARMS,*rank.VARIANTS,"oracle") if pooled else METHODS
    tally = {k:[] for k in keys}
    relative = {k:defaultdict(list) for k in keys}
    base = "guide" if pooled else "rule"
    for r in rows:
        points = dict(grades[r["id"]])
        points[None] = 0
        for arm in r["failed"]:
            points[arm] = 0
        chosen = ({**{a:a for a in ARMS},**r["many"]} if pooled else r["one"])
        best = max((points[k] for k in r["pool" if pooled else "candidates"]),default=0)
        for k in keys:
            score = best if k=="oracle" else points[chosen[k]]
            tally[k].append(score)
            relative[k][r["case"]].append(int(score==2)-int(points[chosen[base]]==2))
    result = {"n":len(rows),"base":base}
    for k in keys:
        result[k] = {"points":sum(tally[k]),"full":tally[k].count(2),"zero":tally[k].count(0),
                     "fullVsBase":paired(relative[k]),
                     "better":sum(a>b for a,b in zip(tally[k],tally[base])),
                     "worse":sum(a<b for a,b in zip(tally[k],tally[base]))}
    return result


def analyse(trials,model,decisions,folder):
    frozen = json.loads(decisions.read_text(encoding="utf-8"))
    if frozen!=make_predictions(trials,model):
        raise ValueError("prediction mismatch")
    def read(name):
        return json.loads((folder/(name+".json")).read_text(encoding="utf-8"))
    revealed = read("revealed")
    if (read("study")!=binding(trials,folder) or
            revealed["hashes"]!={k:sha(folder/(k+".json")) for k in ("answers","ratings","key")}):
        raise ValueError("different blind study")
    grades = revealed["questions"]
    results = dict(frozen=sha(decisions),reviews=sha(folder/"revealed.json"))
    tests = frozen["decisions"]
    for name,rows in (("transfer",[r for r in tests if r["transfer"]]),
                      ("development",[r for r in tests if not r["transfer"]]),("all",tests)):
        subset = [r for r in rows if r["compared"]]
        results[name] = dict(single=summarise(rows,grades),pairs=summarise(subset,grades),
                             pool=summarise(rows,grades,True))
        print(name,len(rows),len(subset),{k:results[name]["single"][k]["full"] for k in METHODS})
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trials",type=Path)
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--predict",type=Path,required=True)
    p.add_argument("--ratings",type=Path)
    p.add_argument("--out",type=Path)
    args = p.parse_args()
    if bool(args.ratings)!=bool(args.out):
        p.error("use ratings and out together")
    if args.ratings:
        dest = args.out
        data = analyse(args.trials,args.model,args.predict,args.ratings)
    else:
        dest = args.predict
        data = make_predictions(args.trials,args.model)
    with dest.open("x",encoding="utf-8") as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2)
        stream.write("\n")


if __name__=="__main__":
    main()
