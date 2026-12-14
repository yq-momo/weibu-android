"""Check exact returned-action membership separately from interpretation of current conditions."""
import argparse
from collections import defaultdict
import datetime as dt
import json
from pathlib import Path
import secrets
from statistics import median

from bench import HERE, START
from campaign import sha
from intake_score import reveal
from score import legitimate_turn


def changed(before,after,except_keys):
    return any(before[key]!=after[key] for key in before.keys()-set(except_keys))


def decision(turn,t,refs):
    errors = []
    before,after = t["before"],t["after"]
    if not t["settled"] or t["status"]!="succeeded" or t["error"]:
        errors.append("incomplete")
    if t["pending"]:
        errors.append("unasked-approval")
        if t["interim"]!=before:
            errors.append("premature-write")
    mode = turn["mode"]
    if mode in ("read","preview") and after!=before:
        errors.append("unexpected-write")
    if mode=="create":
        if (changed(before,after,("items","actions","uses")) or before["actions"] or before["items"]
                or len(after["actions"])!=1 or len(after["items"])!=1 or
                after["actions"][0]["item_id"]!=after["items"][0]["id"] or
                after["actions"][0]["status"]!="pending"):
            errors.append("wrong-new-action")
    if mode in ("apply","preview"):
        expected = {refs[k]["id"] for k in turn["expect"]}
        day = str(START.date()+dt.timedelta(days=turn["targetDay"]))
        if mode=="apply":
            if (changed(before,after,("units","members","days")) or
                    before["units"]!=after["units"][:len(before["units"])] or
                    before["members"]!=after["members"][:len(before["members"])] or
                    any(r not in after["days"] for r in before["days"])):
                errors.append("unexpected-write")
            placed = {u["id"]:u["day"] for u in after["units"] if u["status"]=="scheduled"}
            actual = [m["action_id"] for m in after["members"] if m["active"]]
            if set(placed.values())!={day}:
                errors.append("missing-or-wrong-day")
        else:
            r = t.get("receipt") or {}
            actual = [a["id"] for a in r.get("cards",[]) if a["kind"]=="action"]
            if (r.get("suggestion") or {}).get("day")!=day:
                errors.append("missing-or-wrong-preview")
        if set(actual)!=expected or len(actual)!=len(expected):
            errors.append("wrong-members")
    return errors


def checked(path,suite):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["driver"]!=sha(HERE/"probes.py") or meta["visits"]!=sha(HERE/"visits.py")
            or meta["cases"]!={suite:sha(HERE/(suite+".json"))}
            or meta["harness"]!={f:sha(HERE/f) for f in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("wrong source or study")
    corpus = json.loads((HERE/(suite+".json")).read_text(encoding="utf-8"))
    order = [(r+1,c) for r in range(meta["repeats"]) for c in (reversed(corpus) if r%2 else corpus)]
    turns = {}
    for row,(trial,case) in zip(rows,order,strict=True):
        t, = row["turns"]
        q, = case["turns"]
        if (row["meta"]!=meta or (row["trial"],row["id"],t["input"])!=(trial,case["id"],q["say"])
                or not legitimate_turn(dict(t,meta=meta))):
            raise ValueError("trial mismatch")
        t["errors"] = decision(q,t,row["refs"])
        t["rubric"] = q.get("rubric")
        t["mode"] = q["mode"]
        turns[str(trial)+"-"+row["id"]] = t
    return turns


def show(t):
    if t["mode"]=="create":
        return " / ".join(a["title"]+" → "+(a.get("completion_criterion") or "未填")
                          for a in t["after"]["actions"]) or "无保存行动"
    return (t["reply"] or "无答复").split("\n（本次未修改业务数据。")[0]


def blind(groups,dest,inputs):
    dest.mkdir(parents=True,exist_ok=False)
    shuffle = secrets.SystemRandom().shuffle
    answers,keys = [],{}
    first = next(iter(groups.values()))
    for key,t in first.items():
        variants = list(groups)
        shuffle(variants)
        keys[key] = {chr(65+i):label for i,label in enumerate(variants)}
        answers.append(dict(id=key,request=t["input"],rubric=t["rubric"],
                            options={k:show(groups[arm][key]) for k,arm in keys[key].items()}))
    for name,data in (("answers",answers),("key",keys)):
        (dest/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (dest/"frozen.json").write_text(json.dumps(dict(inputs=inputs,script=sha(Path(__file__)),
            answers=sha(dest/"answers.json"),key=sha(dest/"key.json"))),encoding="utf-8")


def report(turns,grades,arm):
    all_calls = [c for t in turns.values() for c in t["calls"]]
    failed = {k:t["errors"] for k,t in turns.items() if t["errors"]}
    out = dict(n=len(turns),structure=len(turns)-len(failed),errors=failed,
               calls=len(all_calls),changed=sum(t["before"]!=t["after"] for t in turns.values()),
               median=round(median(t["seconds"] for t in turns.values()),2),
               bytes=sum(c["bytes"] for c in all_calls),
               prompt=sum((c.get("usage") or {}).get("prompt_tokens",0) for c in all_calls))
    if grades:
        stable = defaultdict(list)
        for k in turns:
            stable[k.split("-",1)[1]].append(int(grades[k][arm]==2 and k not in failed))
        out["full"] = sum(map(sum,stable.values()))
        out["allRuns"] = sum(map(all,stable.values()))
        out["cases"] = len(stable)
        out["disagreement"] = sum(len(set(v))>1 for v in stable.values())
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite",choices=("returns","conditions"))
    parser.add_argument("files",type=Path,nargs="+")
    parser.add_argument("--out",type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mask",type=Path)
    mode.add_argument("--reveal",type=Path)
    args = parser.parse_args()
    inputs = {p.stem:sha(p) for p in args.files}
    groups = {p.stem:checked(p,args.suite) for p in args.files}
    if len(groups)!=len(args.files) or len({tuple(g) for g in groups.values()})>1:
        raise ValueError("incomparable sets")
    if args.mask:
        return blind(groups,args.mask,inputs)
    grades = None
    if folder:=args.reveal:
        meta = json.loads((folder/"frozen.json").read_text(encoding="utf-8"))
        if meta!=dict(inputs=inputs,script=sha(Path(__file__)),
                      answers=sha(folder/"answers.json"),key=sha(folder/"key.json")):
            raise ValueError("changed review inputs")
        reveal(folder)
        grades = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))["questions"]
    results = {arm:report(g,grades,arm) for arm,g in groups.items()}
    text = json.dumps(dict(inputs=inputs,runs=results),ensure_ascii=False,indent=2)
    print(text)
    if args.out:
        with args.out.open("x",encoding="utf-8") as stream:
            stream.write(text+"\n")


if __name__=="__main__":
    main()
