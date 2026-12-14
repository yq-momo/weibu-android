"""Additional regression cases. Keep machine end-state checks separate from review of dialogue."""
import argparse
from copy import deepcopy
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
from statistics import median

import score

DEFAULT = Path(__file__).with_name("field.json")


def check(row, e):
    base,actual = row["before"],row["after"]
    def same_except(*keys):
        return all(base[k]==actual[k] for k in base if k not in keys)
    def day(n):
        return (dt.date.fromisoformat(row["day"])+dt.timedelta(days=n)).isoformat()
    def placement(targets):
        return sorted((day(delta),base["actions"][i]["id"]) for i,delta in targets)
    text = re.split(r"\n（(?:系统回执：)?本次未修改",row["reply"] or "")[0]
    failures = []
    if not row["settled"] or row["error"] or not score.legitimate_turn(row) or score.RAW.search(text):
        failures.append("turn")
    if not text:
        failures.append("empty")
    if row["pending"] and "event" not in e:
        failures.append("unexpected-offer")
    if e.get("noOffer") and (row.get("receipt") or {}).get("suggestion"):
        failures.append("wrong-offer")
    if "must" in e:
        # Only count text visible in the answer. A candidate list, hidden metadata
        # or planner trace is not a response to an explicit request for times.
        for term in e["must"]:
            if not re.search(term,text):
                failures.append("answer-missing:"+term)
    if "reply" in e and not re.search(e["reply"],text):
        failures.append("answer-proxy")
    if "avoid" in e and "start" not in e and re.search(e["avoid"],text):
        failures.append("spillover-proxy")
    if "action" in e or "edit" in e:
        failures += score.check(row,e)
    elif "proposal" in e or "noWrite" in e:
        if actual!=base:
            failures.append("unexpected-write")
        if "proposal" in e:
            r = row.get("receipt") or {}
            options = r.get("suggestion",{}).get("days",[])
            slots = [g["day"] for g in options for _ in range(g["count"])]
            ids = [c["id"] for c in r.get("cards",())]
            if len(slots)!=len(ids) or sorted(zip(slots,ids))!=placement(e["proposal"]):
                failures.append("missing-structured-itinerary")
    elif "places" in e:
        assignments = sorted((d,i) for d,i,_ in score.active(actual))
        if assignments!=placement(e["places"]):
            failures.append("placement")
        if not same_except("days","units","members"):
            failures.append("other-writes")
        if e.get("returned"):
            for i in e["returned"]:
                old = base["units"][i]["id"]
                if not any(u["id"]==old and u["status"]=="returned" for u in actual["units"]):
                    failures.append("return")
    elif "correct" in e:
        target,duration,minutes = e["correct"]
        expected = deepcopy(base)
        expected["items"][target]["due_at"] = day(duration)
        expected["actions"][target]["estimated_minutes"] = minutes
        if actual!=expected:
            failures.append("two-field-correction")
    elif "progress" in e:
        i,quote = e["progress"]
        expected = deepcopy(base)
        expected["items"][i]["progress"] = quote
        if expected!=actual:
            failures.append("progress-only")
    elif "start" in e:
        if (not same_except("items","actions") or len(actual["items"])!=1 or len(actual["actions"])!=1
                or actual["items"][0]["status"]!="active" or actual["actions"][0]["status"]!="pending"):
            failures.append("one-step")
        else:
            step = actual["actions"][0]
            if not re.search(e["start"],step["title"]):
                failures.append("not-actionable")
            if re.search(e["avoid"],step["title"]+" "+(step["completion_criterion"] or "")):
                failures.append("requires-third-party")
    elif "event" in e:
        title,delta,start,end,location,note = e["event"]
        failures += score.check(row,{"approve":"createCalendar","interval":[delta,start,end],"title":title})
        saved = (row.get("accepted") or {}).get("events",[])
        if not saved or saved[-1].get("location")!=location or note not in (saved[-1].get("note") or ""):
            failures.append("missing-event-facts")
    else:
        raise ValueError("missing test")
    return sorted(set(failures))


def evaluate(path, cases):
    raw = cases.read_bytes().replace(b"\r\n",b"\n")
    corpus = json.loads(raw)
    rows = [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]
    if not rows or [r["id"] for r in rows]!=[r["id"] for r in corpus]:
        raise ValueError("incomplete suite")
    meta = rows[0]["meta"]
    if meta["casesHash"]!=hashlib.sha256(raw).hexdigest() or meta["dry"]:
        raise ValueError("fixture mismatch")
    table = {}
    for r,c in zip(rows,corpus):
        if (meta!=r["meta"] or c["text"]!=r["input"] or not all(
                t["model"]==meta["model"]=="gpt-5.6-luna" and t["modelProvider"]=="openai"
                and t["reasoningEffort"]==meta["effort"]=="medium" for t in r["calls"])):
            raise ValueError("mixed trials or model")
        errors = check(r,c["expect"])
        table[c["id"]] = {"errors":errors,"directChange":r["before"]!=r["after"],
                          "readOnly":bool(c["expect"].get("noWrite") or c["expect"].get("proposal")),
                          "calls":len(r["calls"]),"local":score.local_answer(r),"seconds":r["seconds"]}
    return {"meta":meta,"passed":sum(not s["errors"] for s in table.values()),
            "total":len(rows),"readOnlyChanged":sum(s["readOnly"] and s["directChange"] for s in table.values()),
            "medianSeconds":round(median(r["seconds"] for r in rows),2),
            "calls":sum(s["calls"] for s in table.values()),"cases":table}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files",type=Path,nargs="+")
    p.add_argument("--cases",type=Path,default=DEFAULT)
    p.add_argument("--out",type=Path)
    args = p.parse_args()
    results = {k:evaluate(f,args.cases) for k,f in score.labels(args.files)}
    for k,v in results.items():
        print(k,{i:value for i,value in v.items() if i not in ("meta","cases")})
        print({n:e["errors"] for n,e in v["cases"].items() if e["errors"]})
    if args.out:
        args.out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
