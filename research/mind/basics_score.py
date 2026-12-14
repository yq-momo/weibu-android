"""Score six held-back pairs twice per checkout without selecting a nicer reply.

Read relevance is a lexical screen. Keep it separate from state checks. Count
answers, unapproved writes and complete pairs. Do not infer aggregate accuracy.
"""
import argparse
import copy
import datetime as dt
import json
from pathlib import Path
import re

from campaign import HERE, sha
from score import legitimate_turn

CASES = HERE/"basics.json"
PIN = "44696e8e43ca0fa4bc24f155671f632255390f741e7ab3d1d99e7913c09de749"


def effect(goal, before, actual):
    kind = goal["kind"]
    keys = {"capture":{"items","actions"}, "schedule":{"units","members"}, "event":{"events"},
            "knowledge":{"knowledge"}, "edit":{"actions"}, "read":set()}[kind]
    if actual.keys()!=before.keys() or any(actual[t]!=before[t] for t in before.keys()-keys):
        return False
    if kind=="read":
        return True
    if kind=="edit":
        expected = copy.deepcopy(before)
        expected["actions"][-1][goal["field"]] = goal["value"]
        return actual==expected
    if any(len(actual[t])!=1 for t in keys):
        return False
    if kind=="capture":
        a, = actual["actions"]
        i, = actual["items"]
        return ("展板" in a["title"] and "取" in a["title"] and a["estimated_minutes"]==goal["minutes"]
                and a["item_id"]==i["id"] and i["status"]=="active" and i["due_at"] is None
                and a["status"]=="pending")
    if kind=="schedule":
        u, = actual["units"]
        m, = actual["members"]
        return (u["day"]=="2030-04-08" and u["status"]=="scheduled" and m["active"]==1
                and u["id"]==m["unit_id"] and m["action_id"]==before["actions"][0]["id"])
    if kind=="event":
        event, = actual["events"]
        return ("投影" in event["title"] and event["status"]=="confirmed"
                and event["timezone"]=="Asia/Shanghai" and all(
                    dt.datetime.fromisoformat(event[k+"_at"])==dt.datetime.fromisoformat(goal[v])
                    for k,v in (("starts","start"),("ends","end"))))
    if kind=="knowledge":
        entry, = actual["knowledge"]
        return ("剪辑" in (entry["scope"] or "") and entry["status"]=="active"
                and entry["method_key"] is not None and "工程" in entry["content"]
                and bool(re.search("复制|备份|副本",entry["content"])))
    raise ValueError("Unknown goal")


def score(case, row):
    goal = case["goal"]
    read = goal["kind"]=="read"
    confirm = goal["kind"] in ("knowledge","event")
    offered = bool(row["pending"])
    changed = row["before"]!=row["after"]
    wrong_write = changed and (read or confirm or offered)
    reasons = []
    if wrong_write:
        reasons.append("unexpected-direct-write")
    if not row["settled"] or row["error"] or row["status"]!=("retry" if offered else "succeeded"):
        reasons.append("incomplete")
    if (read and offered) or (confirm and not offered):
        reasons.append("wrong-authority")
    actual = row["accepted"] if offered else row["after"]
    if not actual or not effect(goal,row["before"],actual):
        reasons.append("wrong-final-state")
    if not (row.get("reply") or "").strip() or any(
            not re.search(rx,row["reply"]) for rx in goal.get("terms",())):
        reasons.append("review-answer")
    return dict(ok=not reasons, stateOk=not (set(reasons)-{"review-answer"}), errors=reasons,
                unexpectedDirectWrite=wrong_write, pending=offered, calls=len(row["calls"]))


def load(path):
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    if sha(CASES)!=PIN or [v["id"] for v in cases]!=[v["id"] for v in rows]:
        raise ValueError("Expected the complete frozen corpus in order")
    meta = rows[0]["meta"]
    if (meta["casesHash"]!=PIN or meta["adapter"]!=sha(HERE/"luna.py")
            or meta["dry"] or meta["model"]!="gpt-5.6-luna" or meta["effort"]!="medium"):
        raise ValueError("Incompatible experiment")
    if any(r["meta"]!=meta or r["input"]!=c["text"] or not legitimate_turn(r)
           for r,c in zip(rows,cases)):
        raise ValueError("Check model, source and inputs")
    return rows


def compare(base, subject):
    sets = [[load(path) for path in paths] for paths in (base,subject)]
    if any(len(side)!=2 or side[0][0]["meta"]!=side[1][0]["meta"] for side in sets):
        raise ValueError("Require exactly two complete runs on each source")
    if len({run[0]["meta"]["runtimeHash"] for side in sets for run in side})!=2:
        raise ValueError("Expected two distinct systems")
    if any([r["before"] for r in run]!=[r["before"] for r in sets[0][0]]
           for side in sets for run in side):
        raise ValueError("Initial business state differs")
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    results = {}
    for name,side in zip(("base","subject"),sets):
        checks = [{c["id"]:score(c,r) for c,r in zip(cases,rows)} for rows in side]
        stable = {c["id"]:all(run[c["id"]]["ok"] for run in checks) for c in cases}
        pairs = {c["domain"]:all(stable[t["id"]] for t in cases if t["domain"]==c["domain"]) for c in cases}
        results[name] = dict(meta=side[0][0]["meta"], runs=checks, both=stable, pairs=pairs,
                             totals={k:[sum(x[k] for x in run.values()) for run in checks]
                                     for k in ("ok","stateOk","unexpectedDirectWrite","pending","calls")})
    return results


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base", required=True, type=Path, nargs=2)
    cli.add_argument("--subject", required=True, type=Path, nargs=2)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    files = args.base + args.subject
    if len({sha(p) for p in files})!=4:
        cli.error("Duplicate trace file")
    results = compare(args.base,args.subject)
    for name,value in results.items():
        print(name,value["totals"],sum(value["both"].values()),sum(value["pairs"].values()))
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(results,f,ensure_ascii=False,indent=2)
        f.write("\n")
