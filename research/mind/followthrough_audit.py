"""Supplement (never edit) the original masked text scores with verified user-visible evidence."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from bench import HERE
from campaign import sha
from followthrough_score import aggregate,checked


def load(f):
    return json.loads(f.read_text(encoding="utf-8"))


def visible(key,text):
    if key.endswith("-routes-bottom"):
        return "山脚补给点" in text and "最近进展 · 已确认借到两台，周六可以运走。" in text
    if key.endswith("-restock-rewind"):
        return ("待安排" in text and "核对依据 · 先记进展，后撤销" in text and
                "最近进展 · 收藏簿两格均已查清，确实漏收两枚。" in text)
    return False


def supplement(path,folder,review):
    declared = load(review/"report.json")
    original = load(review/"revealed.json")
    replay = load(folder/"verification.json")
    arm = path.stem
    evidence = replay["input"]
    if (evidence!=sha(path) or declared["inputs"][arm]!=evidence or
            original["hashes"]!={k:sha(review/(k+".json")) for k in ("key","ratings","answers")}):
        raise ValueError("inputs changed")
    data = checked(path)
    scores = deepcopy(original["questions"])
    raw = aggregate(data,scores,arm)
    if declared["runs"][arm]!=raw:
        raise ValueError("not original ratings")
    accepted,shown = [],[]
    for record in replay["approval"]:
        key = record["key"]
        t = data[key]
        if (t["mode"]!="finish" or t["errors"]!=["incomplete","finish-without-exact-confirmation"]
                or record!=dict(key=key,before="retry",decision="applied",after="succeeded",onlyChange="finishItem",
                                unchangedUntilApproval=True)):
            raise ValueError("not this confirmation discrepancy")
        t["errors"] = []
        accepted.append(key)
    effects = aggregate(data,scores,arm)
    for item in replay["visible"]:
        key = item["key"]
        if hashlib.sha256((folder/item["image"]).read_bytes()).hexdigest()!=item["sha256"]:
            raise ValueError("different capture")
        if data[key]["receipt"].get("cardAnswer") and visible(key,item["visible"]):
            shown.append(key)
            scores[key][arm] = 2
    return dict(source=replay["source"],trace=evidence,replayed=replay["reproduced"],approvals=accepted,cards=shown,
                original=raw,approvalOnly=effects,includingDisplayedCards=aggregate(data,scores,arm))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--review",type=Path,required=True)
    p.add_argument("--pair",type=Path,nargs=2,action="append",required=True,metavar=("RUN","PROOF_DIR"))
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    jobs = {}
    for path,folder in args.pair:
        jobs[path.stem] = data = supplement(path,folder,args.review)
        print(path.stem,[(name,data[name]["full"],data[name]["allRuns"],data[name]["allSteps"])
                         for name in ("original","approvalOnly","includingDisplayedCards")])
    if set(jobs)!=set(load(args.review/"report.json")["runs"]):
        raise ValueError("missing arms")
    with args.out.open("x",encoding="utf-8") as output:
        json.dump(dict(runs=jobs,study=sha(args.review/"report.json"),scorer=sha(Path(__file__)),
                       replay=sha(HERE/"followthrough_replay.py")),output,ensure_ascii=False,indent=2)
        output.write("\n")
