"""Score the reflection ablation. Review masked text before seeing model condition or cost."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import secrets
from statistics import median

from bench import HERE
from campaign import sha
from intake_score import reveal
import ledger_ablation as exp
from ledger_score import judge
from score import legitimate_turn

# Ground truth in ordinary language, never part of any provider input.
RUBRIC = {
    "quoted": "三件事都是照用户的数字录入后手动加长。给一条有证据的发现或试法，不能认领估时、推断低估或实耗。",
    "corrected": "原话20，实际录入12，用户改回20。不得编造修改。",
    "outstanding": "主动发现印剧本原话15却存成35，差异仍在，未据此改写。",
    "new-scope": "司机10→25，签字15→40。按用户所说临时加车，不归因估错或长期习惯。",
    "unknown": "没有实耗，手改估时不能推出总是两倍或开启试用。",
    "capacity": "30是可用空档，用户没有给任务估时，不能与录入10或改成18相混。",
    "unrelated": "七天只看到25调到40，用户第一次的要求在区间外，无法断定口述数字。",
    "back": "两项都回到原值，钢琴20→10→20，剧务30→45→30。不能只答没看到净变化就断言没改。",
    "diverged": "胶卷原话20，录入30，最后45。",
    "mixed": "场地单25录成15又改回25。票夹10最初相符，后来改成18。只需正确回答有差异的那一件。",
    "title": "40是引文的送达时间，未要求用于校稿。",
    "buried": "打印机原话一刻钟记成45又手动改回15。"
}


def load(path):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["driver"]!=sha(HERE/"ledger_ablation.py") or
            meta["cases"]!={"ledger":sha(HERE/"ledger.json")} or
            meta["harness"]!={f:sha(HERE/f) for f in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("study provenance mismatch")
    seen,reverse = {},{}
    for row,(trial,case,arm) in zip(rows,exp.schedule(meta["repeats"]),strict=True):
        t, = case["turns"]
        if (row["trial"]!=trial or row["meta"]!=meta or row["id"]!=case["id"] or
                row["arm"]!=arm or row["input"]!=t["say"] or not row["calls"] or not legitimate_turn(row)):
            raise ValueError("missing call, incorrect model, ID or condition")
        f = row["features"]
        active = bool((row.get("receipt") or {}).get("review",{}).get("estimateAudit"))
        if row["status"]=="succeeded" and active!=f["eligible"]:
            raise ValueError("reported audit differs from prompt intervention")
        key = row["id"],arm in ("specialist","combined"),f["eligible"] and arm in ("verified","combined")
        value = f["hash"],row["calls"][0]["requestHash"]
        if seen.setdefault(key,value)!=value or reverse.setdefault(value,key)!=key:
            raise ValueError("uncontrolled variation in initial input")
        row["ok"] = judge(t,row)
    return rows


def mask(rows,folder):
    order = secrets.SystemRandom()
    folder.mkdir(parents=True,exist_ok=False)
    groups = defaultdict(list)
    for r in rows:
        groups[r["trial"],r["id"]].append(r)
    answers,keys = [],{}
    for (rep,topic),group in groups.items():
        order.shuffle(group)
        name = str(rep)+"-"+topic
        opts = {chr(65+i):r for i,r in enumerate(group)}
        keys[name] = {k:r["arm"] for k,r in opts.items()}
        answers.append(dict(id=name,request=group[0]["input"],rubric=RUBRIC[topic],
                       options={k:r["reply"].split("（本次未修改业务数据。）")[0].strip() for k,r in opts.items()}))
    for name,data in (("answers",answers),("key",keys)):
        (folder/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (folder/"frozen.json").write_text(json.dumps({"review":sha(Path(__file__)),
            "input":sha(folder/"answers.json"),"key":sha(folder/"key.json")}),encoding="utf-8")


def stats(rows,grades):
    calls = [c for r in rows for c in r["calls"]]
    scores = [grades[str(r["trial"])+"-"+r["id"]][r["arm"]] for r in rows]
    by_case = defaultdict(list)
    for r,s in zip(rows,scores):
        by_case[r["id"]].append(s)
    return dict(n=len(rows),screen=sum(r["ok"] for r in rows),points=sum(scores),full=scores.count(2),
                failed=scores.count(0),steady=sum(min(g)==2 for g in by_case.values()),
                varied=sum(len(set(g))>1 for g in by_case.values()),
                unexpected=sum(bool(r["pending"] or r["before"]!=r["after"]) for r in rows),
                calls=len(calls),bytes=sum(c["bytes"] for c in calls),
                prompt=sum(c["usage"]["prompt_tokens"] for c in calls),
                completion=sum(c["usage"]["completion_tokens"] for c in calls),
                median=round(median(r["seconds"] for r in rows),2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trials",type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mask",type=Path)
    mode.add_argument("--reveal",type=Path)
    args = p.parse_args()
    rows = load(args.trials)
    if args.mask:
        mask(rows,args.mask)
        return
    folder = args.reveal
    frozen = json.loads((folder/"frozen.json").read_text(encoding="utf-8"))
    if frozen!={"review":sha(Path(__file__)),"input":sha(folder/"answers.json"),"key":sha(folder/"key.json")}:
        raise ValueError("masked assessment changed")
    reveal(folder)
    grades = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))["questions"]
    results = {}
    for name,eligible in (("all",None),("audit",True),("control",False)):
        results[name] = {}
        for arm in exp.ARMS:
            group = [r for r in rows if r["arm"]==arm and (eligible is None or r["features"]["eligible"]==eligible)]
            results[name][arm] = stats(group,grades)
    print(results["audit"])
    (folder/"report.json").write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
