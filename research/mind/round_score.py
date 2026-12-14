"""Blind comparison of public stopping criteria, independent of structural correctness."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

from bench import HERE
from campaign import sha
import decision_round as exp
import decision_score as review
from intake_score import judge,reveal
from score import legitimate_turn


def checked(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["driver"]!=sha(HERE/"decision_round.py") or
            meta["repeats"]!=2 or meta["cases"]!={f:sha(HERE/(f+".json")) for f in exp.FILES} or
            meta["harness"]!={f:sha(HERE/f) for f in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("different study")
    inputs,distinct,eligibility = {},{},{}
    for row,(n,c,arm) in zip(rows,exp.schedule(meta["repeats"]),strict=True):
        if (row["meta"]!=meta or row["trial"]!=n or row["arm"]!=arm or row["id"]!=c["id"]
                or row["input"]!=c["text"] or not row["calls"] or not legitimate_turn(row)):
            raise ValueError("unexpected trial")
        features = row["features"]
        eligible = features["capture"]
        key,stimulus = (c["id"],arm if eligible else None),(features["hash"],row["calls"][0]["requestHash"])
        if (eligibility.setdefault(c["id"],eligible)!=eligible or inputs.setdefault(key,stimulus)!=stimulus
                or distinct.setdefault(stimulus,key)!=key):
            raise ValueError("initial exposure changed")
        if "options" in features:
            if not eligible or arm not in ("label","rank") or (arm=="label" and len(features["options"])!=1):
                raise ValueError("exposure outside assigned arm")
        row.update(errors=judge(row,c),rubric=c["rubric"],transfer=c["transfer"],domain=c["domain"])
    return rows


def binding(path,folder):
    return dict(trials=sha(path),review=sha(HERE/"decision_score.py"),scorer=sha(Path(__file__)),
                input=sha(folder/"answers.json"),key=sha(folder/"key.json"),
                judge=sha(HERE/"intake_score.py"))


def comparison(rows,grades):
    with patch.object(review.exp,"ARMS",exp.ARMS):
        report = review.result(rows,grades)
    # A good caption cannot rescue a bad transaction. Keep both available.
    domains = sorted({r["domain"] for r in rows})
    for name,items in (("all",rows),("exposed",[r for r in rows if r["features"]["capture"]]),
                       ("new",[r for r in rows if r["transfer"]]),
                       ("newExposed",[r for r in rows if r["transfer"] and r["features"]["capture"]]),
                       ("control",[r for r in rows if not r["features"]["capture"]]),
                       *(("domain-"+d,[r for r in rows if r["domain"]==d]) for d in domains)):
        by_arm = report.setdefault(name,{})
        for arm in exp.ARMS:
            cases = {}
            for r in items:
                if r["arm"]==arm:
                    value = grades[str(r["trial"])+"-"+r["id"]][arm]
                    cases.setdefault(r["id"],[]).append(int(value==2 and not r["errors"]))
            by_arm.setdefault(arm,{}).update(joint=sum(map(sum,cases.values())),jointBoth=sum(map(all,cases.values())),
                jointVaried=sum(len(set(v))>1 for v in cases.values()),n=sum(map(len,cases.values())))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trials",type=Path)
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument("--mask",type=Path)
    action.add_argument("--reveal",type=Path)
    args = p.parse_args()
    rows = checked(args.trials)
    folder = args.mask or args.reveal
    if args.mask:
        review.mask(rows,folder)
        (folder/"study.json").write_text(json.dumps(binding(args.trials,folder)),encoding="utf-8")
        return
    frozen = json.loads((folder/"study.json").read_text(encoding="utf-8"))
    if frozen!=binding(args.trials,folder):
        raise ValueError("changed blind inputs")
    reveal(folder)
    grades = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))["questions"]
    report = comparison(rows,grades)
    print(report["all"],report["ranker"])
    (folder/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
