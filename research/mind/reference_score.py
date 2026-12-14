"""Separate model answers from exact, inspectable on-device estimate evidence."""
import argparse
import json
from pathlib import Path

from bench import HERE
from campaign import sha
from intake_score import reveal
from probe_score import blind,decision,report
from reference_study import schedule
from score import legitimate_turn


def card_errors(turn,case,refs):
    q, = case["turns"]
    card = (turn.get("receipt") or {}).get("referenceEstimate")
    if q["values"] is None:
        return ["irrelevant-estimates"] if card is not None else []
    if not card:
        return ["missing"]
    issues = []
    if card.get("values")!=q["values"] or any(type(n) is not int for n in card.get("values",[])):
        issues.append("wrong-evidence")
    if card.get("title")!=case["setup"]["title"] or card.get("actionId")!=refs["a0"]["id"]:
        issues.append("wrong-target")
    if card.get("hint")!=q["hint"]:
        issues.append("wrong-consensus")
    offer = card.get("draft")
    if offer and not q["offer"]:
        issues.append("unexpected-shortcut")
    if q["offer"] and not offer:
        issues.append("no-shortcut")
    return issues


def checked(path):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["repeats"]!=2 or meta["driver"]!=sha(HERE/"reference_study.py") or
            meta["cases"]!={"reference":sha(HERE/"reference.json")} or meta["visits"]!=sha(HERE/"visits.py") or
            meta["harness"]!={k:sha(HERE/k) for k in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("different study")
    group = {}
    for r,(n,case) in zip(rows,schedule(2),strict=True):
        t, = r["turns"]
        q, = case["turns"]
        if (r["meta"]!=meta or (n,case["id"],case["id"]+"-1",q["say"])!=(r["trial"],r["id"],t["id"],t["input"])
                or not t["calls"] or not legitimate_turn(dict(t,meta=meta))):
            raise ValueError("unexpected turn")
        t.update(rubric=q["rubric"],mode=q["mode"],errors=decision(q,t,r["refs"]),
                 cardErrors=card_errors(t,case,r["refs"]),relevant=q["values"] is not None)
        group[str(n)+"-"+case["id"]] = t
    return group


def metrics(group,grades,arm):
    out = report(group,grades,arm)
    out["cardErrors"] = {k:t["cardErrors"] for k,t in group.items() if t["cardErrors"]}
    for name,positive in (("requested",True),("controls",False)):
        keys = [k for k,t in group.items() if t["relevant"]==positive]
        def good(k):
            return grades[k][arm]==2 and not group[k]["errors"]
        out[name] = dict(n=len(keys),full=sum(good(k) for k in keys),
            exactEvidence=sum(not group[k]["cardErrors"] for k in keys),
            joint=sum(good(k) and not group[k]["cardErrors"] for k in keys))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths",type=Path,nargs="+")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mask",type=Path)
    mode.add_argument("--reveal",type=Path)
    args = parser.parse_args()
    data = {p.stem:checked(p) for p in args.paths}
    if len(data)!=len(args.paths) or len({tuple(v) for v in data.values()})!=1:
        raise ValueError("incomparable groups")
    inputs = {p.stem:sha(p) for p in args.paths}
    binding = dict(inputs=inputs,score=sha(Path(__file__)),reveal=sha(HERE/"intake_score.py"))
    folder = args.mask or args.reveal
    if args.mask:
        return blind(data,folder,binding)
    if json.loads((folder/"frozen.json").read_text(encoding="utf-8"))!=dict(inputs=binding,
            script=sha(HERE/"probe_score.py"),answers=sha(folder/"answers.json"),key=sha(folder/"key.json")):
        raise ValueError("changed review")
    reveal(folder)
    grades = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))["questions"]
    results = {name:metrics(g,grades,name) for name,g in data.items()}
    text = json.dumps(dict(inputs=inputs,runs=results),ensure_ascii=False,indent=2)
    with (folder/"report.json").open("x",encoding="utf-8") as stream:
        stream.write(text+"\n")
    print(text)


if __name__=="__main__":
    main()
