"""Evaluate business effects, appraisal of results, and stability across visits separately."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from bench import HERE
from campaign import sha
import followthrough as study
from intake_score import reveal
from probe_score import blind,report
from score import legitimate_turn


def errors(t,q,refs):
    problems = []
    if not (t["settled"] and t["status"]=="succeeded" and not t["error"]):
        problems.append("incomplete")
    before,dst = deepcopy(t["before"]),t["after"]
    mode = q["mode"]
    key = refs["i0"]["id"]
    if t["pending"]:
        if t["interim"]!=before:
            problems.append("premature-effect")
        if mode!="finish":
            problems.append("unexpected-approval")
    if mode=="finish":
        if (len(t["pending"])!=1 or t["decision"]!="applied" or
                t["pending"][0]["changes"]!=[dict(type="finishItem",payload={"itemId":key})]):
            problems.append("finish-without-exact-confirmation")
        next(i for i in before["items"] if i["id"]==key)["status"] = "completed"
    if mode=="note":
        next(i for i in before["items"] if i["id"]==key)["progress"] = q["expected"]
    if mode=="add":
        new = dst["actions"][len(before["actions"]):]
        if (len(new)!=1 or new[0]["item_id"]!=key or new[0]["status"]!="pending" or
                not new[0]["title"] or not new[0]["completion_criterion"]):
            problems.append("missing-or-wrong-action")
        else:
            before["actions"].extend(new)
    if before!=dst:
        problems.append("unexpected-write" if mode=="read" else "effect-mismatch")
    return problems


def checked(path):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["study"]!=study.sources() or meta["repeats"]!=2 or
            meta["cases"]!={"followthrough":sha(HERE/"followthrough.json")} or
            meta["harness"]!={k:sha(HERE/k) for k in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("incomparable study")
    result = {}
    for row,(n,c) in zip(rows,study.order(meta["repeats"]),strict=True):
        if (row["trial"]!=n or row["id"]!=c["id"] or row["meta"]!=meta):
            raise ValueError("trial order changed")
        for i,(t,q) in enumerate(zip(row["turns"],c["turns"],strict=True),1):
            if (t["id"]!=c["id"]+"-"+str(i) or t["input"]!=q["say"] or not t["calls"] or
                    not legitimate_turn(dict(t,meta=meta))):
                raise ValueError("unexpected turn")
            t.update(rubric=q["rubric"],errors=errors(t,q,row["refs"]),mode=q["mode"],story=c["id"])
            if q["mode"] in ("add","note","finish"):
                action = t["after"]["actions"][len(t["before"]["actions"]):]
                if q["mode"]=="add":
                    view = " / ".join(r["title"]+" → "+(r["completion_criterion"] or "未填") for r in action)
                else:
                    view = next(r for r in t["after"]["items"] if r["id"]==row["refs"]["i0"]["id"])[
                            "status" if q["mode"]=="finish" else "progress"]
                t["reply"] = "实际结果 "+(view or "没有结果")
            result[str(n)+"-"+c["id"]+"-"+q["key"]] = t
    return result


def aggregate(turns,ratings,arm):
    out = report(turns,ratings,arm)
    if ratings:
        by_story = {}
        for k,t in turns.items():
            ok = not t["errors"] and ratings[k][arm]==2
            by_story.setdefault(k.split("-")[0]+"-"+t["story"],[]).append(ok)
        out["allSteps"] = sum(all(v) for v in by_story.values())
        out["stories"] = len(by_story)
        out["jointFailures"] = {k:ratings[k][arm] for k,t in turns.items()
                                if t["errors"] or ratings[k][arm]!=2}
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("paths",type=Path,nargs="+")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mask",type=Path)
    mode.add_argument("--reveal",type=Path)
    args = p.parse_args()
    inputs = {path.stem:sha(path) for path in args.paths}
    groups = {path.stem:checked(path) for path in args.paths}
    if len(groups)!=len(args.paths) or len({tuple(g) for g in groups.values()})!=1:
        raise ValueError("trial sets differ")
    folder = args.mask or args.reveal
    binding = dict(inputs=inputs,scorer=sha(Path(__file__)),mask=sha(HERE/"probe_score.py"),
                   reveal=sha(HERE/"intake_score.py"))
    if args.mask:
        blind(groups,folder,binding)
        return
    frozen = json.loads((folder/"frozen.json").read_text(encoding="utf-8"))
    if frozen!=dict(inputs=binding,script=sha(HERE/"probe_score.py"),
                    answers=sha(folder/"answers.json"),key=sha(folder/"key.json")):
        raise ValueError("changed review inputs")
    reveal(folder)
    grades = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))["questions"]
    results = {k:aggregate(v,grades,k) for k,v in groups.items()}
    text = json.dumps(dict(inputs=inputs,runs=results),ensure_ascii=False,indent=2)
    with (folder/"report.json").open("x",encoding="utf-8") as stream:
        stream.write(text+"\n")
    print(text)


if __name__=="__main__":
    main()
