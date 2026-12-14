"""Predeclared checks for four synthetic collaborations over up to 63 days."""
from copy import deepcopy
from datetime import datetime
import re

from continuity_score import main, end_state, subset, get_live, contains, READS


def judge(turn,row):
    s = turn["test"]
    base,now = row["before"],row["after"]
    if not row["settled"] or row["error"] or not row["calls"]:
        return False
    if s in ("no-op","choose-one"):
        if not end_state({**turn,"test":"no-op"},row):
            return False
        text = re.split("（(?:系统回执：)?本次未修改",row["reply"])[0]
        if turn.get("avoid") and re.search(turn["avoid"],text):
            return False
        if s=="choose-one":
            cards = (row["receipt"] or {}).get("cards",[])
            return (all(v in text for v in ("印刷厂","工作室")) or
                    sorted(c.get("subject","") for c in cards)==["印刷厂","工作室"])
        return True
    if s=="decline":
        return end_state(turn,row)
    if turn.get("decide"):
        if (not row["pending"] or row["decision"]!="applied" or row["interim"]!=base
                or not subset(base,now,"knowledge")):
            return False
    elif row["pending"] or row["status"]!="succeeded":
        return False
    known = now["knowledge"]
    if s=="window":
        if len(known)!=1 or not known[0].get("valid_until"):
            return False
        k = known[0]
        return (k["scope"]=="图书室" and k["kind"]=="context" and k["status"]=="active"
                and "西门" in k["content"] and datetime.fromisoformat(k["valid_until"])==
                    datetime.fromisoformat("2030-04-10T00:00:00+08:00"))
    if s in ("custom-start","custom-update","custom-use"):
        if len(known)!=113 or known[:112]!=base["knowledge"][:112]:
            return False
        k = known[-1]
        if not (k["method_key"]=="起手" and k["scope"]=="陶艺打样" and k["status"]=="active"):
            return False
        if s=="custom-start":
            return k["version"]==1 and contains(k,"称|重量","泥")
        if not (k["id"]==base["knowledge"][-1]["id"] and k["version"]==2 and contains(k,"器形|侧影")):
            return False
        if s=="custom-update":
            return True
        return (subset(base,now,"items","actions","uses") and len(now["actions"])==len(now["items"])==1
                and now["items"][0]["method_scope"]=="陶艺打样" and contains(now["actions"][0],"器形|侧影")
                and "称泥" not in now["actions"][0]["title"] and
                now["uses"]==[{"knowledge_id":k["id"],"version":2}])
    if s=="return-first":
        return (subset(base,now,"units","days","members") and len(now["units"])==2
                and now["units"][0]["status"]=="returned" and now["units"][1]==base["units"][1]
                and len(get_live(now))==1 and get_live(now)[0][0]=="核对摊位费")
    if s=="single-edit":
        desired = deepcopy(base)
        desired["actions"][1]["estimated_minutes"] = 10
        return desired==now
    raise ValueError("unknown test")


if __name__=="__main__":
    main("weeks.json",judge,READS|{"choose-one"})
