"""Conflicting evidence across sessions. Grade the actual state and provenance.

Read probes are minimum relevance checks. Always inspect the words, especially
negation. Neither these checks nor a change of estimate reveal user satisfaction.
"""
from datetime import datetime
import re

from continuity_score import main, subset


def matches(turn,text):
    return (all(re.search(p,text) for p in turn["matches"]) and
            not (turn.get("avoid") and re.search(turn["avoid"],text)))


def judge(turn,row):
    before,after = row["before"],row["after"]
    kind = turn["test"]
    if not row["settled"] or row["error"]:
        return False
    if "decide" in turn:
        if len(row["pending"])!=1 or row["interim"]!=before:
            return False
        pending = row["pending"][0]["changes"]
        if len(pending)!=1:
            return False
        p = pending[0]["payload"]
        if kind=="reject":
            return (row["decision"]=="rejected" and after==before and pending[0]["type"]=="setMethod"
                    and p.get("scope")=="调研" and p.get("key")=="起步" and matches(turn,p["content"]))
        if row["decision"]!="applied" or not subset(before,after,"knowledge"):
            return False
        keys = after["knowledge"]
        if kind=="today":
            if (pending[0]["type"]!="setKnowledge" or keys[:-1]!=before["knowledge"]
                    or len(keys)!=len(before["knowledge"])+1):
                return False
            v = keys[-1]
            return bool(v["scope"]==turn["scope"] and v["kind"]=="context" and not v["method_key"]
                        and v["status"]=="active" and matches(turn,v["content"]) and v["valid_until"]
                        and datetime.fromisoformat(v["valid_until"])==datetime.fromisoformat("2030-04-09T00:00:00+08:00"))
        assert kind=="replace"
        old = before["knowledge"][0]
        return (pending[0]["type"]=="setMethod" and keys[1:]==before["knowledge"][1:] and len(keys)==2
                and keys[0]=={**old,"content":keys[0]["content"],"version":2} and matches(turn,keys[0]["content"]))
    if row["pending"] or row["status"]!="succeeded":
        return False
    if kind=="read":
        receipt = row["receipt"] or {}
        words = (row["reply"] or "").split("（系统回执")[0].split("（本次未修改业务数据")[0]
        if turn.get("noTrial") and receipt.get("trial"):
            return False
        return before==after and matches(turn,words)
    assert kind in ("one-off","use","fresh","specified")
    if not subset(before,after,"uses","items","actions"):
        return False
    old,new = before["items"],after["items"]
    capture = kind in ("fresh","specified")
    if (len(new)!=len(old)+int(capture) or new[:len(old)]!=old
            or len(after["actions"])!=len(before["actions"])+1 or after["actions"][:-1]!=before["actions"]):
        return False
    step = after["actions"][-1]
    item = new[-1]
    if step["item_id"]!=item["id"] or item["status"]!="active" or step["status"]!="pending" or item["due_at"]:
        return False
    text = " ".join(x for x in (item["title"] if capture else "",step["title"],step["completion_criterion"]) if x)
    if not matches(turn,text) or ("minutes" in turn and step["estimated_minutes"]!=turn["minutes"]):
        return False
    uses = before["uses"]
    if "version" in turn:
        scope = turn.get("scope","调研")
        method = [k for k in before["knowledge"] if k["scope"]==scope and k["method_key"]=="起步"
                  and k["version"]==turn["version"] and k["status"]=="active"]
        if len(method)!=1 or item["method_scope"]!=scope:
            return False
        uses = [*uses,{"knowledge_id":method[0]["id"],"version":turn["version"]}]
    return after["uses"]==uses


if __name__=="__main__":
    main(default="switches.json",judge=judge,reads={"read"})
