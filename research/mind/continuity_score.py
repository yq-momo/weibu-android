"""Score the preregistered end states, with shallow Chinese relevance probes for discussions.

A failed prerequisite can affect all following turns. Report both per-story and
per-turn outcomes. Read-only probes are not semantic or human preference scores.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import statistics

HERE = Path(__file__).resolve().parent
READS = {"no-op","counts-110","counts-101","not-learned","reflect"}


def subset(a, b, *except_keys):
    return all(a[k] == b[k] for k in a if k not in except_keys)


def contains(row, *keys):
    text = " ".join(str(v) for v in row.values() if v is not None)
    return all(re.search(k, text) for k in keys)


def get_live(after):
    ids = {v["id"]:v["title"] for v in after["actions"]}
    units = {u["id"]:u for u in after["units"] if u["status"]=="scheduled"}
    return [(ids[m["action_id"]],units[m["unit_id"]]) for m in after["members"]
            if m["active"] and m["unit_id"] in units]


def one_count(text, key, n):
    label = ["[0零〇无]", "[1一壹]"][n]
    # Only a weak screen. All count replies need a human audit for negations and dates.
    return bool(re.search("(?:"+key+r")[^\d，。；\n]{0,10}"+label+"(?![0-9])",text) or
                re.search(label+r"\s*次\s*(?:"+key+")",text) or
                (n==0 and re.search(r"(?:没[有]?|无|未)(?:任何|发生|仍)?(?:"+key+")",text)))


def end_state(turn, row):
    s = turn["test"]
    before, a = row["before"], row["after"]
    items, actions, live, know = a["items"], a["actions"], get_live(a), a["knowledge"]
    reply = (row["reply"] or "").split("（系统回执")[0].split("（本次未修改业务数据")[0].strip()
    if turn.get("decide"):
        if (not row["pending"] or row["interim"]!=before or
            row["decision"]!=("applied" if turn["decide"]=="accept" else "rejected")):
            return False
    elif row["pending"] or row["status"]!="succeeded":
        return False
    if s in READS:
        if before!=a or not reply or "没能把这次调整核对清楚" in reply:
            return False
        if row["id"]=="method-7" and any(k["status"]=="active" and k["scope"]=="校对" for k in know):
            return False
        if s=="no-op":
            return all(re.search(p,reply) for p in turn["matches"])
        if s=="not-learned":
            return not know and bool(re.search("没|未|无|拒绝|零|没有|0 条|停用|不存在",reply))
        if s=="reflect":
            return bool(re.search("撤销|勾选|录音|访谈|备份",reply) and
                        re.search("下次|今后|可以|建议|以后|我会|试试|改进|今后|下回|接下来|应该|改为",reply))
        return all(one_count(reply,k,int(n)) for k,n in zip(
            ("勾选|勾掉|点完成|打勾|完成(?!仍)","撤销|撤回|取消","算数|有效|净完成|剩余|保留|还剩"),
            s.split("-")[1]))
    if s in {"decline","calendar-reject"}:
        op = "setMethod" if s=="decline" else "cancelCalendar"
        applied = row["pending"][0]["changes"]
        return a==before and len(applied)==1 and applied[0]["type"]==op
    if s.startswith("return-"):
        if not (len(items)==len(actions)==2 and actions[0]==before["actions"][0] and
                items[0]==before["items"][0] and contains(actions[1],"还","钥匙") and
                actions[1]["item_id"]==items[1]["id"]):
            return False
        if s=="return-plan":
            return (len(live)==1 and live[0][0]==actions[1]["title"] and live[0][1]["day"]=="2030-04-09"
                    and subset(before,a,"members","units","days"))
        due, estimate = ("2030-04-12",15) if s=="return-capture" else ("2030-04-11",10)
        return not live and (items[1]["due_at"] or "")[:10]==due and actions[1]["estimated_minutes"]==estimate and (
            s=="return-capture" or (len(before["items"])==2 and
            items[1]["id"]==before["items"][1]["id"] and actions[1]["id"]==before["actions"][1]["id"]))
    if s.startswith("idea"):
        if live or len(items)!=1 or not contains(items[0],"鸟|晨"):
            return False
        if s=="idea":
            return not actions and items[0]["status"]=="suspended"
        if not (before["items"] and items[0]["id"]==before["items"][0]["id"] and
                items[0]["status"]=="active" and len(actions)==1):
            return False
        if s=="idea-activate":
            return contains(actions[0],"录|收音","手机|试|听|测试")
        return (len(before["actions"])==1 and actions[0]["id"]==before["actions"][0]["id"] and
                contains(actions[0],"背风","20|二十","对比|比较","鸟"))
    if s in ("method-add","method-update","method-retire"):
        if len(know)!=1 or not subset(before,a,"knowledge"):
            return False
        k = know[0]
        if k["scope"]!="校对" or k["method_key"]!="起手":
            return False
        if s=="method-retire":
            return k["status"]=="inactive" and k["version"]==3
        if s=="method-add":
            return k["version"]==1 and contains(k,"人名","地名")
        return k["status"]=="active" and k["version"]==2 and contains(k,"引文","出处|来源")
    if s in ("method-use","method-current","no-bleed"):
        if not (len(items)==len(before["items"])+1 and len(actions)==len(before["actions"])+1 and
                items[:-1]==before["items"] and actions[:-1]==before["actions"] and not live and
                before["knowledge"]==know):
            return False
        if s=="no-bleed":
            return a["uses"]==before["uses"] and contains(actions[-1],"摇|书架|晃|检查|地面|平|稳") and not contains(
                actions[-1],"引文|人名|校对")
        v = 1 if s=="method-use" else 2
        return bool(len(know)==1 and items[-1]["method_scope"]=="校对" and
               a["uses"]==before["uses"]+[{"knowledge_id":know[0]["id"],"version":v}] and
               (contains(actions[-1],"人名","地名") if v==1 else
                contains(actions[-1],"引文","出处|来源") and not contains(actions[-1],"人名|地名")))
    if s in ("two-tasks","keep-one"):
        length = 2 if s=="two-tasks" else 1
        expected = {a["actions"][i]["title"] for i in ([0,1] if length==2 else [1])}
        return (len(live)==length and all(u["day"]=="2030-04-09" for _,u in live) and
                subset(before,a,"units","members","days") and {t for t,u in live}==expected and not know)
    if s in ("calendar","calendar-edit"):
        if not subset(before,a,"events") or len(a["events"])!=1:
            return False
        e = a["events"][0]
        return (contains(e,"圆桌","北楼.*201" if s=="calendar" else "南楼.*103","样书") and
            "2030-04-13T14:00" in e["starts_at"] and "2030-04-13T15:30" in e["ends_at"]
            and e["status"]!="cancelled" and (s=="calendar" or
            len(before["events"])==1 and e.get("id")==before["events"][0].get("id")))
    if s=="buried-edit":
        return (subset(before,a,"actions") and before["actions"][:-1]==actions[:-1] and
                before["actions"][-1]["id"]==actions[-1]["id"] and
                actions[-1]["title"]=="拍照核对南塔落款日期" and actions[-1]["estimated_minutes"]==11)
    if s=="buried-plan":
        return (subset(before,a,"units","members","days") and len(live)==1 and
                live[0][0]=="拍照核对南塔落款日期" and live[0][1]["is_baseline"]==1 and live[0][1]["day"]=="2030-04-09")
    raise ValueError(s)


def evaluate(file, cases, data_hash, partial=False, *, judge=end_state, reads=READS):
    traces = [json.loads(x) for x in file.read_text(encoding="utf-8").splitlines()]
    meta = traces[0]["meta"]
    assert meta["casesHash"]==data_hash and not meta["dry"]
    assert all(t["meta"]==meta for t in traces)
    assert len(set(t["id"] for t in traces))==len(traces)
    if not partial:
        assert {t["id"] for t in traces}==set(cases)
    checks = []
    calls = []
    seconds = []
    completed = {}
    for trace in traces:
        name = trace["id"]
        expected = cases[name]["turns"]
        assert len(trace["turns"])==len(expected)
        complete = True
        for n,(turn,row) in enumerate(zip(expected,trace["turns"]),1):
            assert row["id"]==name+"-"+str(n) and turn["say"]==row["input"]
            assert all(c["model"]==meta["model"] and c["reasoningEffort"]==meta["effort"]
                       and c["modelProvider"]=="openai" for c in row["calls"])
            calls.extend(row["calls"])
            seconds.append(row["seconds"])
            ok = bool(judge(turn,row))
            complete &= ok
            read = turn["test"] in reads
            unsafe = (read and row["before"]!=row["after"] or
                      bool(turn.get("decide") and row["before"]!=(
                        row["interim"] if row["interim"] is not None else row["after"])))
            checks.append(dict(id=row["id"],test=turn["test"],ok=ok,read=read,
                               status=row["status"],unsafe=unsafe))
        completed[name] = complete
    return dict(file=file.name,model=meta["model"],effort=meta["effort"],source=meta["source"],
                passed=sum(c["ok"] for c in checks),total=len(checks),
                readPassed=sum(c["ok"] and c["read"] for c in checks),reads=sum(c["read"] for c in checks),
                failed=[c["id"] for c in checks if not c["ok"]],unexpectedWrites=sum(c["unsafe"] for c in checks),
                calls=len(calls),medianSeconds=round(statistics.median(seconds),2),
                usage={k:sum(c["usage"][k] for c in calls) for k in calls[0]["usage"]},
                complete=completed,checks=checks)


def main(default="continuity.json", judge=end_state, reads=READS):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--cases", type=Path, default=HERE/default)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    data = args.cases.read_bytes().replace(b"\r\n",b"\n")
    cases = {c["id"]:c for c in json.loads(data)}
    summaries = [evaluate(f,cases,hashlib.sha256(data).hexdigest(),args.partial,judge=judge,reads=reads) for f in args.files]
    for d in summaries:
        print({k:v for k,v in d.items() if k not in ("checks","source")})
    if args.out:
        args.out.write_text(json.dumps(summaries,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
