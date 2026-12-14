"""Paired, counterbalanced removal of ONE mechanism, never disabling transaction guards.

The code below is lab-only. Full and on-demand get the same deterministic
records, tool set, calculator, verification code and inference effort. Only
the first suggestion in the input context is removed. A request may still
call preview_day and use the answer normally. Do not run with other data.
"""
import argparse
import contextlib
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

import bench
from campaign import manifest, sha
from luna import Codex
import field_score
import score

HERE = Path(__file__).resolve().parent
SELECTION = {"development":("plan","no-room","unknown","plan-ask"),
             "intervals":None}


def cases():
    for family, only in SELECTION.items():
        for case in json.loads((HERE/(family+".json")).read_text(encoding="utf-8")):
            if only is None or case["id"] in only:
                yield family,case


def schedule(repeats):
    for i in range(repeats):
        for j,(family,case) in enumerate(cases()):
            order = ["default","on-demand"]
            if (i+j)%2:
                order.reverse()
            yield from ((i+1,family,case,arm) for arm in order)


def experiment(args):
    root = args.source.resolve()
    sys.path[:0] = [str(root), str(root/"modules")]
    from seed_guard import require_seed_digest
    from mind_dialog import Workbench
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    config = manifest(root,SELECTION,not args.dry)
    meta = dict(config,harnessHash=sha(Path(__file__)),repeats=args.repeats)
    tasks = list(schedule(args.repeats))
    previous = []
    if args.resume and args.out.is_file():
        previous = [json.loads(s) for s in args.out.read_text(encoding="utf-8").splitlines()]
        if len(previous)>len(tasks):
            raise ValueError("Too many results")
        for (i,family,case,arm),row in zip(tasks,previous):
            if (row["meta"]!=meta or (row["id"],row["trial"],row["family"],row["arm"])!=
                    (case["id"],i,family,arm)):
                raise ValueError("Changed runtime, corpus, order or run settings")
    original = Workbench._context
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for i,family,case,arm in tasks[len(previous):]:
            opportunity = []
            def context(desk):
                data = original(desk)
                opportunity.append("optionalPlan" in data)
                if arm=="on-demand":
                    data.pop("optionalPlan",None)
                    # start() already drops any plan that was not actually shown.
                return data
            start = time.monotonic()
            with patch.object(Workbench,"_context",context):
                row = bench.run(args,case,fixture)
            if len(opportunity)!=1:
                raise ValueError("Unexpected route, do not count as an ablation")
            row.update(meta=meta,trial=i,family=family,arm=arm,hadPreview=opportunity[0],
                       seconds=round(time.monotonic()-start,3))
            stream.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()
            print(i,row["id"],arm,row["hadPreview"],len(row["calls"]),row["status"],flush=True)
    if config!=manifest(root,SELECTION,not args.dry):
        raise ValueError("Runtime changed")


def compare(path):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    tasks = list(schedule(meta["repeats"]))
    # The original collector used the same trial order, inputs and scoring rules.
    # Its report collided on development/unknown vs intervals/unknown.
    collectors = {sha(Path(__file__)), "d776f86ab006e0b85196174ba3140c8f3eb889b77e2c33cbce40ffa296bd3fbd"}
    if len(rows)!=len(tasks) or meta["dry"] or meta["harnessHash"] not in collectors:
        raise ValueError("Incomplete or incompatible experiment")
    by = {}
    for (i,family,case,arm),row in zip(tasks,rows):
        if (row["meta"]!=meta or (row["id"],row["trial"],row["family"],row["arm"])!=
                (case["id"],i,family,arm) or sha(HERE/(family+".json"))!=meta["cases"][family] or
                row["input"]!=case["text"] or not score.legitimate_turn(row) or not row["calls"]):
            raise ValueError("Unpaired or unverified model results")
        judge = score.check if family=="development" else field_score.check
        errors = judge(row,case["expect"])
        calls = row["calls"]
        by.setdefault(family+"/"+row["id"],{}).setdefault(arm,[]).append({
            "hadPreview":row["hadPreview"],"errors":errors,"pass":not errors,"calls":len(calls),
            "bytes":sum(c["bytes"] for c in calls),"seconds":row["seconds"],
            "changedOnRead":"noWrite" in case["expect"] and row["before"]!=row["after"]})
    groups = {}
    for key,items in by.items():
        mask = {r["hadPreview"] for arm in items.values() for r in arm}
        if len(mask)!=1:
            raise ValueError("Inputs diverged")
        groups.setdefault("affected" if True in mask else "no-change",[]).append(key)
    result = {}
    for name,ids in groups.items():
        stats = {}
        for arm in ("default","on-demand"):
            trials = [by[i][arm] for i in ids]
            all_rows = [t for ts in trials for t in ts]
            stats[arm] = dict(items=len(trials),attempts=len(all_rows),
                allPass=sum(all(t["pass"] for t in ts) for ts in trials),
                sometimes=sum(len({t["pass"] for t in ts})==2 for ts in trials),
                **{k:sum(t[k] for t in all_rows) for k in ("pass","calls","bytes","changedOnRead")})
        result[name] = stats
    return {"summary":result,"meta":meta,"items":by}


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--repeats",type=int,choices=[1,2,3],default=2)
    p.add_argument("--resume",action="store_true")
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--luna",action="store_true")
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--check",type=Path)
    args=p.parse_args()
    if args.check:
        result=compare(args.check)
        print(result["summary"])
        args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    elif args.source:
        experiment(args)
    else:
        p.error("--source required for experiments")
