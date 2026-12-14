"""Blindly compare useful support, ordinary commands, costs and repeatability separately."""
import argparse
from copy import deepcopy
import datetime as dt
import json
from pathlib import Path
from statistics import median

from bench import HERE
from campaign import sha
from intake_score import reveal
from probe_score import blind,report
from score import legitimate_turn
import support_study as study


def issues(t,q):
    if not (t["settled"] and t["status"]=="succeeded" and not t["error"] and not t["pending"]):
        return ["not-settled"]
    before,dst = deepcopy(t["before"]),t["after"]
    mode = q["domain"]
    if mode=="capture":
        if len(dst["items"])!=1 or len(dst["actions"])!=1:
            return ["missing-capture"]
        item,step = dst["items"][0],dst["actions"][0]
        if (item["status"]!="active" or step["status"]!="pending" or step["item_id"]!=item["id"]
                or step["estimated_minutes"] or item["due_at"] or "校对" not in step["title"]
                or "我累了" not in step["title"] or "说说" not in step["title"]):
            return ["wrong-capture"]
        before.update(items=[item],actions=[step])
    if mode=="edit":
        before["actions"][0]["estimated_minutes"] = 15
    if mode=="move":
        unit, = (u for u in before["units"] if u["position"]==2)
        tomorrow = (dt.date.fromisoformat(t["day"])+dt.timedelta(days=1)).isoformat()
        # moveUnit archives the source group, deactivates membership and
        # assigns that same action to a new group. It never edits day in place.
        previous = {u["id"] for u in before["units"]}
        fresh = [u for u in dst["units"] if u["id"] not in previous]
        if len(fresh)!=1 or fresh[0]["is_baseline"] not in (0,1):
            return ["wrong-move"]
        new = fresh[0]
        original, = (m for m in before["members"] if m["unit_id"]==unit["id"])
        unit.update(status="returned")
        original.update(active=0)
        before["members"].append(dict(original,unit_id=new["id"],active=1))
        before["units"].append(dict(unit,id=new["id"],day=tomorrow,status="scheduled",position=1,
                                    is_baseline=new["is_baseline"]))
        if not any(d["day"]==tomorrow for d in before["days"]):
            before["days"].append(dict(day=tomorrow,capacity_minutes=None,baseline_minutes=None))
    return [] if before==dst else ["unexpected-change" if mode in ("normal","listen","choose") else "effect-mismatch"]


def visible(row,q):
    receipt = row.get("receipt") or {}
    text = "" if receipt.get("cardAnswer") else (row.get("reply") or "").split("\n（系统回执")[0].split("\n（本次未修改业务数据")[0]
    chunks = [text] if text and text!="变更详情见下方。" else []
    for c in receipt.get("cards",[]):
        value = [c.get("title"),c.get("criterion"),c.get("progress"),c.get("day")]
        if c.get("minutes"):
            value.append(str(c["minutes"])+" 分钟")
        chunks.append("卡片 · "+" · ".join(str(v) for v in value if v))
    if receipt.get("choices"):
        chunks.append("选项 · "+" / ".join(receipt["choices"]))
    if receipt.get("relief"):
        chunks.append("附减量试算")
    if q["domain"]=="move":
        chunks.append("现有行动日期 "+"/".join(u["day"] for u in row["after"]["units"] if u["status"]=="scheduled"))
    return "\n".join(chunks) or "无可见答复"


def checked(path):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    meta = rows[0]["meta"]
    if (meta["dry"] or meta["driver"]!=sha(HERE/"support_study.py") or
            meta["repeats"]!=2 or meta["cases"]!={"support":sha(HERE/"support.json")} or
            meta["harness"]!={f:sha(HERE/f) for f in ("bench.py","continuity.py","luna.py","campaign.py")}):
        raise ValueError("wrong study")
    index,back,groups = {},{},{arm:{} for arm in study.ARMS}
    for row,(trial,q,arm) in zip(rows,study.schedule(2),strict=True):
        if (row["meta"]!=meta or row["trial"]!=trial or row["arm"]!=arm or row["id"]!=q["id"]
                or row["input"]!=q["text"] or not row["calls"] or not legitimate_turn(row)):
            raise ValueError("unexpected turn")
        f = row["features"]
        expected = q["domain"] if q["domain"] in ("choose","listen") else None
        if f["route"]!=expected:
            raise ValueError("bad routing")
        key = (q["id"],arm if expected else None)
        stimulus = f["hash"],row["calls"][0]["requestHash"]
        if index.setdefault(key,stimulus)!=stimulus or back.setdefault(stimulus,key)!=key:
            raise ValueError("delivery drift")
        if (expected and arm in ("quiet","both") and
                (f["tools"] or any(t["tools"] for t in row["calls"]))):
            raise ValueError("offered tools")
        row.update(errors=issues(row,q),rubric=q["rubric"],mode="read",reply=visible(row,q))
        groups[arm][str(trial)+"-"+q["id"]] = row
    keys = list(next(iter(groups.values())))
    return {arm:{k:g[k] for k in keys} for arm,g in groups.items()}


def metrics(group,grades,arm):
    result = {}
    for name in ("listen","choose","both","control","all"):
        subset = {k:r for k,r in group.items() if name=="all" or r["domain"]==name or
                  (name=="both" and r["features"]["route"]) or
                  (name=="control" and not r["features"]["route"])}
        rs = report(subset,grades,arm)
        rs["score"] = sum(grades[k][arm] if not t["errors"] else 0 for k,t in subset.items())
        rs["zero"] = sum(not grades[k][arm] or bool(t["errors"]) for k,t in subset.items())
        rs["medianCharacters"] = median(len(t["reply"]) for t in subset.values())
        rs["callsWithNoTools"] = sum(not t["features"]["tools"] for t in subset.values())
        result[name] = rs
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mask",type=Path)
    mode.add_argument("--reveal",type=Path)
    args = p.parse_args()
    groups = checked(args.run)
    binding = dict(run=sha(args.run),scorer=sha(Path(__file__)),reveal=sha(HERE/"intake_score.py"))
    folder = args.mask or args.reveal
    if args.mask:
        return blind(groups,folder,binding)
    if json.loads((folder/"frozen.json").read_text(encoding="utf-8"))!=dict(inputs=binding,
            script=sha(HERE/"probe_score.py"),answers=sha(folder/"answers.json"),key=sha(folder/"key.json")):
        raise ValueError("changed review")
    reveal(folder)
    grades = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))["questions"]
    results = {arm:metrics(g,grades,arm) for arm,g in groups.items()}
    for k,v in results.items():
        print(k,[(name,r["full"],r["n"],r["allRuns"],r["bytes"]) for name,r in v.items()])
    with (folder/"report.json").open("x",encoding="utf-8") as out:
        json.dump(dict(inputs=binding,runs=results),out,ensure_ascii=False,indent=2)
        out.write("\n")


if __name__=="__main__":
    main()
