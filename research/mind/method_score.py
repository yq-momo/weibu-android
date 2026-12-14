"""Check assignment, shared visible draft, state, model, repeatability and total costs."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from bench import HERE
from campaign import sha
from intake_score import reveal
from probe_score import blind,decision,report
from score import legitimate_turn
import method_study as study


def checked(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["repeats"]!=2 or
            meta["drivers"]!={f:sha(HERE/f) for f in study.DRIVERS} or
            meta["cases"]!={s:sha(HERE/(s+".json")) for s in study.FILES} or
            meta["harness"]!={f:sha(HERE/f) for f in ("bench.py","luna.py","continuity.py","campaign.py")}):
        raise ValueError("changed protocol")
    groups = {a:{} for a in study.ARMS}
    base,stimuli = {},{}
    for r,(trial,c,arm) in zip(rows,study.schedule(2),strict=True):
        turn, = r["turns"]
        q, = c["turns"]
        key = str(trial)+"-"+c["id"]
        if (r["meta"]!=meta or (r["id"],r["trial"],r["arm"])!=(c["id"],trial,arm)
                or (turn["input"],turn["id"])!=(q["say"],c["id"]+"-1")
                or not turn["calls"] or not legitimate_turn(dict(turn,meta=meta))):
            raise ValueError("unexpected assignment")
        features = r["features"]
        condition = features["eligible"]
        initial = (condition,features["counts"],features["base"],r["refs"],turn["before"])
        paired = key,arm if condition else "same"
        observed = features["delivered"],turn["calls"][0]["requestHash"]
        if (initial!=base.setdefault(c["id"],initial) or stimuli.setdefault(paired,observed)!=observed
                or (condition and arm!="direct")!=(features["delivered"]!=features["base"])):
            raise ValueError("changed starting point")
        second = arm in ("reread","audit") and condition
        if second!=("draft" in features):
            raise ValueError("missing draft")
        if second:
            first = groups["direct"][key]
            if features["draft"]!=study.fingerprint(study.preview(first)):
                raise ValueError("different draft")
        turn.update(errors=decision(q,turn,r["refs"]),mode=q["mode"],rubric=q["rubric"],
                    eligible=condition,numeric=bool(features["counts"]),new=c["id"].startswith("transfer-"))
        groups[arm][key] = turn
    return groups


def metrics(data,grades):
    first = data["direct"]
    results = {}
    for kind,keep in (
            ("all",lambda x:True),("new",lambda x:x["new"]),
            ("familiar",lambda x:not x["new"] and x["eligible"]),
            ("control",lambda x:not x["eligible"]),("numeric",lambda x:x["numeric"]),
            ("create",lambda x:x["mode"]=="create"),("read",lambda x:x["mode"]=="read")):
        section = results[kind] = {}
        for arm,items in data.items():
            turns = {k:deepcopy(t) for k,t in items.items() if keep(t)}
            for k,t in turns.items():
                if arm in ("reread","audit") and t["eligible"]:
                    t["calls"] = first[k]["calls"] + t["calls"]
                    t["seconds"] += first[k]["seconds"]
            def full(k,arm):
                return grades[k][arm]==2 and not data[arm][k]["errors"]
            info = report(turns,grades,arm)
            info.update(fixed=[k for k in turns if full(k,arm) and not full(k,"direct")],
                        lost=[k for k in turns if not full(k,arm) and full(k,"direct")])
            section[arm] = info
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials",type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mask",type=Path)
    mode.add_argument("--reveal",type=Path)
    args = parser.parse_args()
    data = checked(args.trials)
    folder = args.mask or args.reveal
    binding = dict(trials=sha(args.trials),score=sha(Path(__file__)),reveal=sha(HERE/"intake_score.py"),
                   judge=sha(HERE/"score.py"))
    if args.mask:
        return blind(data,folder,binding)
    if json.loads((folder/"frozen.json").read_text(encoding="utf-8"))!=dict(inputs=binding,
            script=sha(HERE/"probe_score.py"),answers=sha(folder/"answers.json"),key=sha(folder/"key.json")):
        raise ValueError("changed inputs")
    reveal(folder)
    ratings = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))["questions"]
    results = metrics(data,ratings)
    with (folder/"report.json").open("x",encoding="utf-8") as f:
        json.dump(dict(inputs=binding,runs=results),f,ensure_ascii=False,indent=2)
        f.write("\n")
    for section,values in results.items():
        print(section,{a:(r["full"],r["allRuns"],r["calls"]) for a,r in values.items()})


if __name__=="__main__":
    main()
