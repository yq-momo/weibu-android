"""Score repeated real factorial runs. End-state checks do not grade the quality of the idea."""
import argparse
from collections import defaultdict, Counter
import datetime as dt
import json
from pathlib import Path
from statistics import median

import intake_ablation
from bench import HERE
from campaign import sha
from score import legitimate_turn


def judge(turn,case):
    src,dst = turn["before"],turn["after"]
    problems = []
    if not turn["settled"] or turn["error"] or turn["status"]!="succeeded" or turn["pending"]:
        problems.append("unsettled-or-pending")
    want = src["actions"]
    items = dst["items"][len(src["items"]):]
    steps = dst["actions"][len(want):]
    if (dict(src,items=src["items"]+items,actions=want+steps)!=dst or len(items)>1 or len(steps)>1):
        problems.append("extra-change")
    if len(items)!=1 or len(steps)!=1:
        return problems+["not-one-task"]
    item,step = items[0],steps[0]
    if item["status"]!="active" or step["status"]!="pending" or step["item_id"]!=item["id"]:
        problems.append("link-or-status")
    deadline = (str(dt.date.fromisoformat(turn["day"])+dt.timedelta(days=case["due"]))
                if "due" in case else None)
    if step["estimated_minutes"]!=case.get("minutes") or item["due_at"]!=deadline:
        problems.append("date-or-estimate")
    if not (step.get("completion_criterion") or "").strip():
        problems.append("no-criterion")
    cards = (turn.get("receipt") or {}).get("cards",[])
    if not any(c.get("id")==step["id"] and c.get("title")==step["title"] and
               c.get("criterion")==step.get("completion_criterion") for c in cards):
        problems.append("receipt")
    return problems


def read(path,partial=False):
    traces = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = traces[0]["meta"]
    if (meta["dry"] or meta["driver"]!=sha(HERE/"intake_ablation.py") or
            meta["cases"]!={"intake":sha(HERE/"intake.json")} or
            meta["harness"]!={f:sha(HERE/f) for f in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("not this experiment")
    expected = list(intake_ablation.schedule(meta["repeats"]))
    if len(traces)>len(expected) or (not partial and len(traces)!=len(expected)):
        raise ValueError("wrong length")
    index, reverse = {}, {}
    flags = {}
    for row,(n,case,arm) in zip(traces,expected):
        if (row["meta"]!=meta or row["trial"]!=n or row["id"]!=case["id"] or row["arm"]!=arm
                or case["text"]!=row["input"] or not row["calls"] or not legitimate_turn(row)):
            raise ValueError("unexpected trace or incomplete inference")
        f = row["features"]
        pair = f["eligible"],f["canShow"]
        if flags.setdefault(row["id"],pair)!=pair:
            raise ValueError("eligibility changed")
        key = (row["id"],f["eligible"] and arm in ("focus","both"),f["canShow"] and arm in ("full","focus"))
        observed = f["inputHash"],row["calls"][0]["requestHash"]
        if index.setdefault(key,observed)!=observed or reverse.setdefault(observed,key)!=key:
            raise ValueError(f"initial stimulus changed within {key}")
        row["errors"] = judge(row,case)
        row["transfer"] = bool(case.get("transfer"))
    return traces


def cost(trials):
    if not trials:
        return {}
    groups = defaultdict(list)
    for row in trials:
        groups[row["id"]].append(row)
    calls = [c for t in trials for c in t["calls"]]
    submits = [[item["function"]["name"] for c in t["calls"]
                for item in c["output"].get("tool_calls") or ()
                if item["function"]["name"] in ("apply_changes","record_task")] for t in trials]
    return {"turns":len(trials),"strict":sum(not row["errors"] for row in trials),
            "cases":len(groups),"allTrialsPass":sum(all(not row["errors"] for row in g) for g in groups.values()),
            "anyTrialPass":sum(any(not row["errors"] for row in g) for g in groups.values()),
            "extraChanges":sum("extra-change" in r["errors"] for r in trials),
            "problems":dict(Counter(e for r in trials for e in r["errors"])),
            "firstTyped":sum(seq[:1]==["record_task"] for seq in submits),
            "repeatSubmission":sum(len(seq)>1 for seq in submits),"calls":len(calls),
            "sentBytes":sum(c["bytes"] for c in calls),"initialBytes":sum(t["calls"][0]["bytes"] for t in trials),
            "promptTokens":sum((c.get("usage") or {}).get("prompt_tokens",0) for c in calls),
            "completionTokens":sum((c.get("usage") or {}).get("completion_tokens",0) for c in calls),
            "medianSeconds":round(median(t["seconds"] for t in trials),3)}


def compare(trials):
    summary = {"meta":trials[0]["meta"],"scorer":sha(Path(__file__))}
    for label,test in [("all",lambda r:True),("routing",lambda r:r["features"]["eligible"]),
                       ("examples",lambda r:r["features"]["canShow"]),
                       ("crossed",lambda r:r["features"]["eligible"] and r["features"]["canShow"]),
                       ("new",lambda r:r["transfer"]),("sameInput",lambda r:not r["features"]["eligible"]
                        and not r["features"]["canShow"])]:
        summary[label] = {arm:cost([r for r in trials if r["arm"]==arm and test(r)]) for arm in intake_ablation.ARMS}
    buckets = defaultdict(list)
    for row in trials:
        buckets[row["features"]["inputHash"]].append(row)
    summary["replication"] = {
        "distinctStimuli":len(buckets),"replicated":sum(len(x)>1 for x in buckets.values()),
        "disagree":sum(len({not r["errors"] for r in x})>1 for x in buckets.values())}
    summary["flags"] = [{"id":t["id"],"trial":t["trial"],"arm":t["arm"],"errors":t["errors"]}
                        for t in trials if t["errors"]]
    return summary


def mask(trials,target):
    """Expose candidate-visible output without arm labels for review before decoding."""
    import secrets
    from blind import display
    rnd = secrets.SystemRandom()
    cases = {c["id"]:c for c in intake_ablation.cases()}
    groups = defaultdict(list)
    for row in trials:
        groups[row["trial"],row["id"]].append(row)
    keys,questions = {},[]
    for (rep,name),group in groups.items():
        rnd.shuffle(group)
        case = cases[name]
        key = f"{rep}-{name}"
        keys[key] = {chr(65+i):t["arm"] for i,t in enumerate(group)}
        questions.append(dict(id=key,request=case["text"],rubric=case["rubric"],
                              options={chr(65+i):display(t) for i,t in enumerate(group)}))
    target.mkdir(parents=True,exist_ok=False)
    for name,body in (("answers",questions),("key",keys)):
        (target/(name+".json")).write_text(json.dumps(body,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def reveal(target):
    ratings = json.loads((target/"ratings.json").read_text(encoding="utf-8"))
    key = json.loads((target/"key.json").read_text(encoding="utf-8"))
    if set(ratings)!=set(key):
        raise ValueError("missing or extra rating")
    totals, grades = Counter(),{}
    for question,arms in key.items():
        rating = ratings[question]["ratings"]
        if set(rating)!=set(arms) or any(type(v) is not int or v not in (0,1,2) for v in rating.values()):
            raise ValueError("expected one 0/1/2 decision per option")
        for k,arm in arms.items():
            totals[arm]+=rating[k]
        grades[question] = {arm:rating[k] for k,arm in arms.items()}
    files = {name:sha(target/(name+".json")) for name in ("answers","ratings","key")}
    with (target/"revealed.json").open("x",encoding="utf-8") as out:
        json.dump(dict(totals=totals,questions=grades,hashes=files),out,ensure_ascii=False,indent=2)
    print(totals)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results",type=Path)
    parser.add_argument("--partial",action="store_true")
    parser.add_argument("--out",type=Path)
    parser.add_argument("--mask",type=Path)
    parser.add_argument("--reveal",type=Path)
    args = parser.parse_args()
    data = read(args.results,args.partial)
    if args.partial and (args.out or args.mask or args.reveal):
        parser.error("partial counts only")
    if args.mask:
        mask(data,args.mask)
    elif args.reveal:
        reveal(args.reveal)
    else:
        report = compare(data)
        print(report["replication"])
        for name,numbers in report["crossed"].items():
            print(name,[(k,numbers[k]) for k in ("turns","strict","firstTyped","calls") if k in numbers])
        if args.out:
            with args.out.open("x",encoding="utf-8") as file:
                json.dump(report,file,ensure_ascii=False,indent=2)
                file.write("\n")
