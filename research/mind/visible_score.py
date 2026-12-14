"""Secondary outcome audit. Keep the original frozen scorer and its results.

These rules were developed *after* inspecting failures. Apply them symmetrically,
report their deltas, and never present a rescored run as an unseen validation.
Only user-visible, verified evidence can replace a lexical relevance screen.
"""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path
import re


def revision(turn,expected):
    src,dst = turn["before"],turn.get("accepted")
    if not dst or "error" in dst:
        return False
    matches = [(n,row) for n,row in enumerate(src["knowledge"]) if row.get("method_key")
               and row["scope"]==expected["scope"] and row["status"]=="active"]
    if len(matches)!=1:
        return False
    n,old = matches[0]
    if len(src["knowledge"])!=len(dst.get("knowledge",[])):
        return False
    new = dst["knowledge"][n]
    content = new.get("content") or ""
    want = src["knowledge"][:]
    want[n] = dict(old,content=content,version=old["version"]+1)
    return bool(dst==dict(src,knowledge=want) and re.search(expected["title"],content) and
                re.search(r"(?:原始记录|抽样).*(?:再|然后|之后|后|才|决定).*反例",content,re.S))


def covers_actions(turn):
    src = turn["before"]
    [item] = src["items"]
    expected = {a["id"]:a for a in src["actions"] if a["status"]=="pending" and a["item_id"]==item["id"]}
    if not expected:
        return False
    shown = (turn.get("receipt") or {}).get("cards",[])
    if not shown:
        return all(a["title"] in (turn["reply"] or "") for a in expected.values())
    return (len(shown)==len(expected) and {c.get("id") for c in shown}==expected.keys()
            and all(c.get("kind")=="action" and c.get("title")==expected[c["id"]]["title"]
                    and c.get("minutes")==expected[c["id"]]["estimated_minutes"] for c in shown))


# Supplementary read-only clock questions. Bounds are from the user's text,
# indices from the immutable fiction, not the order chosen by the model.
CLOCKS = {"fragments-ask":(0,"14:00","15:30",{1,2}), "cross-ask":(1,"09:00","10:15",{0,1})}


def grounded_timeline(turn):
    days,lo,hi,indices = CLOCKS[turn["id"]]
    day = dt.date.fromisoformat(turn["day"])+dt.timedelta(days=days)
    def moment(clock):
        return dt.datetime.fromisoformat(f"{day}T{clock}:00+08:00")
    snapshot = turn["before"]
    receipt = turn.get("receipt") or {}
    suggestion = receipt.get("suggestion") or {}
    cards = receipt.get("cards") or []
    if not (receipt.get("view") and suggestion.get("day")==str(day) and len(cards)==len(indices)):
        return False
    expected = {snapshot["actions"][i]["id"]:snapshot["actions"][i] for i in indices}
    if {c.get("id") for c in cards}!=expected.keys():
        return False
    spans = suggestion.get("timeline",{}).get("spans")
    if spans!=[c.get("exampleTime") for c in cards]:
        return False
    occupied = [(dt.datetime.fromisoformat(ev["starts_at"]),dt.datetime.fromisoformat(ev["ends_at"]))
                for ev in snapshot["events"] if ev["status"]!="cancelled"]
    prev = moment(lo)
    for c in cards:
        a = expected[c["id"]]
        if (c.get("kind")!="action" or c.get("minutes")!=a["estimated_minutes"] or
                c.get("title")!=a["title"] or not re.fullmatch(r"\d\d:\d\d–\d\d:\d\d",c.get("exampleTime") or "")):
            return False
        try:
            start,end = map(moment,c["exampleTime"].split("–"))
        except ValueError:
            return False
        if (not prev<=start<end<=moment(hi) or end-start!=dt.timedelta(minutes=c["minutes"])
                or any(start<y and end>x for x,y in occupied)):
            return False
        prev = end
    if turn["id"]=="fragments-ask":
        # A clock digit such as 15:25 must not satisfy a duration question.
        answer = turn["reply"] or ""
        if any(n!="25" for n in re.findall(r"(?:最长|最多)[^\d。]{0,10}(\d+)\s*分钟",answer)):
            return False
        if not re.search(r"(?:25|二十五)\s*(?:分钟|分(?:[，。]|$))",answer):
            return False
    return True


def audited(suite,case,turn,original):
    """Map a pre-existing failure list to a second verified judgment, without editing it."""
    errors = list(original)
    def replace(terms,test,problem):
        errors[:] = [e for e in errors if e not in terms]
        if not test:
            errors.append(problem)

    ident = case["id"]
    if suite=="acceptance" and ident=="ad-correction-02":
        replace({"memory-count","memory-scope"},revision(turn,case["expect"]),"method-not-revised-in-place")
    if suite=="acceptance" and ident=="ad-temporary-02":
        replace({"relevance-proxy"},covers_actions(turn),"missing-requested-actions")
    if suite=="intervals" and ident in CLOCKS and (turn.get("receipt") or {}).get("suggestion"):
        replace({e for e in errors if e.startswith("answer-missing:")},grounded_timeline(turn),"unverified-timeline")
    if case["expect"].get("next") and len(turn["before"]["items"])==1:
        new = turn["after"]["actions"][len(turn["before"]["actions"]):]
        if len(new)==1 and (new[0]["item_id"]!=turn["before"]["items"][0]["id"] or
                            new[0]["status"]!="pending"):
            errors.append("continuation-target")
    return errors


def report(folder,suites):
    import paired
    import campaign
    manifest = paired.read(folder/"manifest.json")
    audits = {}
    for suite in suites:
        cases = paired.read(campaign.HERE/(suite+".json"))
        _,traces,notes = paired.evaluate(folder,suite,manifest)
        raw = notes["errors"]
        detail = []
        for case,turn in zip(cases,traces):
            assert case["id"]==turn["id"]
            original = raw.get(case["id"],[])
            adjusted = audited(suite,case,turn,original)
            if original or adjusted:
                detail.append(dict(id=turn["id"],original=original,audited=adjusted))
        audits[suite] = dict(total=len(cases),original=len(cases)-len(raw),
                             audited=len(cases)-sum(bool(r["audited"]) for r in detail),review=detail)
    return {"source":manifest["source"],"runtime":manifest["runtimeHash"],"suites":audits}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders",type=Path,nargs="+")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--suites",nargs="+",choices=["acceptance","development","intervals"],
                        default=["acceptance","development","intervals"])
    args = parser.parse_args()
    if len(Counter(f.name for f in args.folders))!=len(args.folders):
        parser.error("campaign names must be unique")
    result = {f.name:report(f,args.suites) for f in args.folders}
    for k,t in result.items():
        print(k,{s:(c["original"],c["audited"]) for s,c in t["suites"].items()})
    with args.out.open("x",encoding="utf8") as out:
        json.dump(result,out,ensure_ascii=False,indent=2)
        out.write("\n")
