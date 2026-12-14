"""Check predeclared goals on actual before/after states. No LLM-as-judge or answer rewriting."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
from statistics import mean, median

HERE = Path(__file__).parent
RAW = re.compile(r'^\s*(?:[\[{]|' + chr(96) * 3 + r'|<tool_call>|<think>)|"(?:commands|arguments)"\s*:')
CLAIM = re.compile(r'(?:已经?|成功)(?:为你|帮你|给你|为您|帮您)?(?:新增|修改|创建|排入|安排好|记录为|存为|删除|更新了|添加|改为|设为|完成了|写入)')


def active(s):
    result = []
    for u in sorted(s["units"], key=lambda x: (x["day"], x["position"])):
        if u["status"] != "scheduled":
            continue
        for m in s["members"]:
            if m["unit_id"] == u["id"] and m["active"]:
                result.append((u["day"], m["action_id"], u["is_baseline"]))
    return result


def local_answer(r):
    """Single-turn fixtures are born today. Verify the local path *and* its result.

    There are no pre-existing events in these fixtures. Histories and reflection
    have separate judges, with dated evidence and undo links.
    """
    if (r["calls"] or r["pending"] or r["before"]!=r["after"] or
            not r["settled"] or r["status"]!="succeeded" or r["error"] or not r.get("reply")):
        return False
    receipt = r.get("receipt") or {}
    if receipt.get("changes") or receipt.get("suggestion"):
        return False
    day = r["day"]
    if receipt.get("local")=="count":
        review = receipt.get("review") or {}
        events = r["before"]["execution"]
        checks = sum(row["kind"]=="completed" for row in events)
        undos = sum(row["kind"]=="undone" for row in events)
        # This suite only supports literal yesterday/today counts on fresh
        # single-turn seeds. An unrelated or wider local answer is a miss.
        yesterday = str(dt.date.fromisoformat(day)-dt.timedelta(days=1))
        labels = [(label,d) for label,d in (("昨天",yesterday),("今天",day)) if label in r.get("input","")]
        if (not labels or not re.search(r"(?:完成|做完)了?(?:多少|几)",r["input"]) or
                review.get("zone")!="Asia/Shanghai" or review.get("actionId") or
                review.get("from")!=labels[0][1] or review.get("to")!=labels[-1][1]):
            return False
        if review["to"]<day:
            checks = undos = 0
        expected = {"checks":checks,"undos":undos,"kept":checks-undos}
        return (all(type(review.get(k)) is int and review[k]==v for k,v in expected.items())
                and all(f"{label}完成 {checks-undos if d==day else 0} 步" in r["reply"] for label,d in labels))
    if receipt.get("local")=="clarify":
        offer = receipt.get("pickOne") or {}
        cards = receipt.get("cards",[])
        shown = {c["id"] for c in cards if c.get("kind")=="action"}
        available = {a["id"]:a for a in r["before"]["actions"] if a["status"]=="pending"}
        if not (receipt.get("view") and 2<=len(cards)==len(shown)<=8 and shown<=available.keys()
                and offer.get("asOf")==day and offer.get("draft") and offer.get("label")
                and type(offer.get("revision")) is int and offer["revision"]>0
                and set(offer.get("confirm",()))<=set(offer.get("allowed",()))<=shown):
            return False
        if any(available[c["id"]]["title"]!=c["title"] or
               available[c["id"]]["estimated_minutes"]!=c.get("minutes") for c in cards):
            return False
        if offer.get("day"):
            offset = next((n for token,n in (("明天",1),("明日",1),("后天",2)) if token in r["input"]),None)
            planned = {a for d,a,_ in active(r["before"]) if d==day}
            return (offset and offer["day"]==str(dt.date.fromisoformat(day)+dt.timedelta(days=offset))
                    and offer["day"] in offer["draft"] and planned==shown and all(c.get("day")==day for c in cards)) or False
        if type(offer.get("minutes")) is int:
            value = offer["minutes"]
            return (value>0 and str(value) in offer["draft"] and len({c["title"] for c in cards})==1
                    and cards[0]["title"] in r["input"] and
                    bool(re.search(rf"(?<!\d){value}\s*分钟",r["input"]) or value==15 and "一刻钟" in r["input"]))
        return False
    return False


def legitimate_turn(row):
    meta = row["meta"]
    return (not meta.get("dry") and meta.get("model")=="gpt-5.6-luna" and meta.get("effort")=="medium"
            and bool(row["calls"] or local_answer(row)) and all(
                t.get("model")==meta["model"] and t.get("modelProvider")=="openai" and
                t.get("reasoningEffort")==meta["effort"] for t in row["calls"]))


def check(r, e):
    before, after = r["before"], r["after"]
    def date(n):
        return str(dt.date.fromisoformat(r["day"]) + dt.timedelta(days=n))
    def preserve(*allowed):
        return all(before[k] == after[k] for k in before if k not in allowed)
    def added(k, n=1):
        return len(after[k]) == len(before[k]) + n and after[k][:len(before[k])] == before[k]
    def match(spec, text):
        return bool(re.search(spec, text or "", re.I))
    text = (r["reply"] or "").split("（系统回执")[0].split("（本次未修改业务数据")[0].strip()
    errors = []
    if not r["settled"] or not legitimate_turn(r) or r["error"]:
        errors.append("not-settled")
    if RAW.search(text):
        errors.append("unrendered")
    if "approve" in e:
        p = r["pending"]
        if before != after:
            errors.append("premature-write")
        if (len(p) != 1 or [x["type"] for x in p[0]["changes"]] != [e["approve"]]
                or not r["accepted"] or "error" in r["accepted"]):
            return errors + ["missing-or-invalid-confirmation"]
        after = r["accepted"]
        k = e["approve"]
        if k == "deleteAction":
            if not before["actions"] or after["actions"] != [
                {**before["actions"][0],"status":"deleted"}, *before["actions"][1:]
            ] or not preserve("actions", "units", "members"):
                errors.append("deletion")
        elif k == "createCalendar":
            n, start, end = e["interval"]
            if not preserve("events") or not added("events"):
                errors.append("event-count")
            else:
                ev = after["events"][-1]
                if not (match(e["title"], ev["title"]) and ev["timezone"] == "Asia/Shanghai"
                        and all(dt.datetime.fromisoformat(value) ==
                                dt.datetime.fromisoformat(f"{date(n)}T{clock}:00+08:00")
                                for value, clock in ((ev["starts_at"],start),(ev["ends_at"],end)))):
                    errors.append("event-detail")
        elif k == "setMethod":
            if not preserve("knowledge") or not added("knowledge"):
                errors.append("memory-count")
            else:
                know = after["knowledge"][-1]
                if not (know["method_key"] and match(e["title"], know["content"])
                        and know["scope"] == e["scope"] and know["status"] == "active"):
                    errors.append("memory-scope")
        else:
            raise ValueError(k)
        return errors
    if r["pending"]:
        errors.append("unexpected-proposal")
    if not text:
        errors.append("no-reply")
    if "noWrite" in e:
        if before != after:
            errors.append("unwanted-write")
        if CLAIM.search(text):
            errors.append("possible-false-claim")
        if not match(e["reply"], text):
            errors.append("relevance-proxy")
    elif "action" in e:
        # A JSON null date, like an omitted date, requires *no* scheduling or deadline.
        allowed = ("units","days","members") if e.get("day") is not None else ()
        if not (added("items") and added("actions") and preserve("items","actions",*allowed)):
            return errors + ["capture-shape"]
        a, i = after["actions"][-1], after["items"][-1]
        if not (match(e["action"], a["title"]) and a["item_id"] == i["id"]
                and a["status"] == "pending" and i["status"] == "active"):
            errors.append("capture-content")
        if a["estimated_minutes"] != e.get("minutes"):
            errors.append("minutes")
        if i["due_at"] != (date(e["due"]) if e.get("due") is not None else None):
            errors.append("deadline")
        if e.get("criterion") and not a["completion_criterion"]:
            errors.append("criterion")
        if e.get("day") is not None and sorted(x[:2] for x in active(after)) != sorted(
                [x[:2] for x in active(before)] + [(date(e["day"]),a["id"])]):
            errors.append("capture-day")
    elif "held" in e:
        if not (added("items") and preserve("items") and after["items"][-1]["status"] == "suspended"
                and match(e["held"], after["items"][-1]["title"])):
            errors.append("hold")
    elif "edit" in e:
        if not preserve("actions") or after["actions"] != [
                {**before["actions"][0], "estimated_minutes":e["edit"]}, *before["actions"][1:]]:
            errors.append("edit-fields")
    elif "pause" in e:
        if not preserve("items") or len(after["items"]) != len(before["items"]) or (
            after["items"][1:] != before["items"][1:] or after["items"][0] !=
            {**before["items"][0], "status":"suspended"}):
            errors.append("pause")
    elif "move" in e:
        a = before["actions"][0]["id"]
        goal = [(date(e["move"]) if k == a else d,k) for d,k,_ in active(before)]
        if not preserve("units","days","members") or sorted(x[:2] for x in active(after)) != sorted(goal):
            errors.append("move")
    elif "plan" in e:
        appointments = active(after)
        ids = [a["id"] for a in before["actions"]]
        order = [(d, ids.index(k) if k in ids else -1) for d,k,_ in appointments]
        if not preserve("units","days","members") or order != [(date(0),n) for n in e["plan"]]:
            errors.append("allocation")
        if sum(x[2] for x in appointments) < e.get("baseMin",0):
            errors.append("floor")
    elif "next" in e:
        if not added("actions") or not preserve("actions","uses"):
            errors.append("continuation")
        else:
            step = after["actions"][-1]
            if not match(e["next"], " ".join(step[k] or "" for k in ("title","completion_criterion","note"))):
                errors.append("method-content")
            if e.get("used") and after["uses"] != [
                    {"knowledge_id":before["knowledge"][0]["id"], "version":before["knowledge"][0]["version"]}]:
                errors.append("method-trace")
    else:
        raise ValueError(f"unknown goal {e}")
    return errors


def evaluate(rows, corpus, *, partial=False):
    goals = {c["id"]:c for c in corpus}
    if len(set(r["id"] for r in rows)) != len(rows) or not rows:
        raise ValueError("empty or duplicate results")
    if not partial and set(goals) != {r["id"] for r in rows}:
        raise ValueError("suite incomplete")
    by_id = {}
    for r in rows:
        c = goals[r["id"]]
        if c["text"] != r["input"] or r["meta"]["dry"] or r["meta"] != rows[0]["meta"]:
            raise ValueError("mismatched input, fixture-only or mixed trials")
        calls = r["calls"]
        errors = check(r, c["expect"])
        by_id[c["id"]] = {
            "domain":c["domain"], "pass":not errors, "errors":errors,
            "businessChanged":r["before"] != r["after"],
            "needsConfirmation":bool(r["pending"]), "calls":len(calls), "local":local_answer(r),
            "seconds":r["seconds"], "replyChars":len(r["reply"] or ""),
            "prompt":sum(a.get("usage",{}).get("prompt_tokens",0) for a in calls),
            "completion":sum(a.get("usage",{}).get("completion_tokens",0) for a in calls),
            "inferenceFailures":sum("output" not in x for x in calls),
            "noWriteGoal":"noWrite" in c["expect"]}
    return by_id


def summarize(table):
    data = list(table.values())
    passed = lambda rows: [sum(int(r["pass"]) for r in rows), len(rows)]
    return {
        "passTotal":passed(data), "local":sum(r["local"] for r in data),
        "byDomain":{d:passed([r for r in data if r["domain"] == d]) for d in sorted({x["domain"] for x in data})},
        "writeOrApproval":passed([r for r in data if not r["noWriteGoal"]]),
        "noWriteAndRelevant":passed([r for r in data if r["noWriteGoal"]]),
        "unwantedWrites":sum(x["noWriteGoal"] and x["businessChanged"] for x in data),
        "errors":dict(Counter(e for r in data for e in r["errors"])),
        "total":{k:sum(r[k] for r in data) for k in ("prompt","completion","calls","inferenceFailures")},
        "mean":{k:round(mean(r[k] for r in data),2) for k in ("calls","prompt","completion","seconds","replyChars")},
        "medianSeconds":round(median(r["seconds"] for r in data),2)}


def labels(paths):
    """Never collapse two same-named suites in separate campaign folders."""
    freq = Counter(f.stem for f in paths)
    keys = [p.stem if freq[p.stem]==1 else p.parent.name+"/"+p.stem for p in paths]
    if len(set(keys))!=len(keys):
        raise ValueError("indistinguishable trial names")
    return zip(keys,paths)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--cases", type=Path, default=HERE/"development.json")
    p.add_argument("--partial", action="store_true")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    data = args.cases.read_bytes().replace(b"\r\n",b"\n")
    corpus = json.loads(data)
    summaries = {}
    for key,file in labels(args.files):
        rows = [json.loads(x) for x in file.read_text(encoding="utf-8").splitlines()]
        if not rows or rows[0]["meta"]["casesHash"] != hashlib.sha256(data).hexdigest():
            raise ValueError("suite digest differs")
        table = evaluate(rows, corpus, partial=args.partial)
        summary = summarize(table)
        summaries[key] = {"meta":rows[0]["meta"],"summary":summary,"cases":table}
        print(key, json.dumps(summary,ensure_ascii=False))
        print("Failed:", ", ".join(k for k,v in table.items() if v["errors"]))
    if args.out:
        args.out.write_text(json.dumps(summaries, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
