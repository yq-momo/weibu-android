"""Blindly assess the chosen and discarded actions. Report authority and cost separately."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import secrets

from bench import HERE
from campaign import sha
import decision_search as exp
from intake_score import cost,judge,reveal
from score import legitimate_turn


def load(path):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["driver"]!=sha(HERE/"decision_search.py") or
            meta["cases"]!={"decisions":sha(HERE/"decisions.json")} or
            meta["harness"]!={f:sha(HERE/f) for f in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("study provenance mismatch")
    hashes,distinct = {},{}
    for r,(rep,case,arm) in zip(rows,exp.schedule(meta["repeats"]),strict=True):
        if (r["trial"]!=rep or r["meta"]!=meta or r["id"]!=case["id"] or r["arm"]!=arm or
                case["text"]!=r["input"] or not r["calls"] or not legitimate_turn(r)):
            raise ValueError("unexpected trial or incomplete inference")
        f = r["features"]
        key = r["id"],arm if f["capture"] else None
        value = f["hash"],r["calls"][0]["requestHash"]
        if hashes.setdefault(key,value)!=value or distinct.setdefault(value,key)!=key:
            raise ValueError("initial stimulus changed")
        r["errors"] = judge(r,case)
        r["rubric"] = case["rubric"]
        r["transfer"] = case.get("transfer",False)
    return rows


def mask(rows,folder):
    order = secrets.SystemRandom()
    folder.mkdir(parents=True,exist_ok=False)
    groups = defaultdict(list)
    for r in rows:
        groups[r["trial"],r["id"]].append(r)
    answers,keys = [],{}
    for (rep,name),group in groups.items():
        q = f"{rep}-{name}"
        options = []
        for r in group:
            cards = (r.get("receipt") or {}).get("cards",[])
            # Compare only visible action and stopping rule, never justify a
            # missing action from a plausible rationale in the assistant text.
            view = " / ".join((c.get("title","")+" → "+(c.get("criterion") or "未填")) for c in cards)
            options.append((r["arm"],view or "无已保存的行动"))
            f = r["features"]
            if not r["errors"] and len(f.get("options",[]))==2:
                selected = f["options"][f["chosen"]]
                if view!=selected["step"]+" → "+selected["doneWhen"]:
                    raise ValueError("selected step differs from committed card")
                alt = f["options"][1-f["chosen"]]
                options.append(("other",alt["step"]+" → "+alt["doneWhen"]))
        order.shuffle(options)
        keys[q] = {chr(65+i):arm for i,(arm,_) in enumerate(options)}
        answers.append(dict(id=q,request=group[0]["input"],rubric=group[0]["rubric"],
                            options={chr(65+i):v for i,(_,v) in enumerate(options)}))
    for name,data in (("answers",answers),("key",keys)):
        (folder/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (folder/"frozen.json").write_text(json.dumps({"review":sha(Path(__file__)),
            "input":sha(folder/"answers.json"),"key":sha(folder/"key.json")}),encoding="utf-8")


def result(rows,grades):
    report = {}
    for group,items in (("all",rows),("exposed",[r for r in rows if r["features"]["capture"]]),
            ("new",[r for r in rows if r["transfer"]])):
        report[group] = {}
        for arm in exp.ARMS:
            tests = [r for r in items if r["arm"]==arm]
            pairs = defaultdict(list)
            values = []
            for r in tests:
                value = grades[str(r["trial"])+"-"+r["id"]][arm]
                pairs[r["id"]].append(value)
                values.append(value)
            report[group][arm] = {**cost(tests),"points":sum(values),"full":values.count(2),
                "failed":values.count(0),"bothFull":sum(min(v)==2 for v in pairs.values()),
                "varied":sum(len(set(v))>1 for v in pairs.values())}
    order = Counter()
    for r in rows:
        g = grades[str(r["trial"])+"-"+r["id"]]
        if r["arm"]=="rank" and "other" in g:
            order["total"] += 1
            order["choseSecond"] += int(r["features"]["chosen"]==1)
            order["chosen"] += g["rank"]
            order["first"] += g["other" if r["features"]["chosen"] else "rank"]
            order["possible"] += max(g["other"],g["rank"])
            order["worse"] += int(g["other"]>g["rank"])
    report["ranker"] = dict(order)
    return report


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
    report = result(rows,grades)
    print(report["all"],report["ranker"])
    (folder/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
