"""Replay archived synthetic proposals through the current writer and UI receipt path.

Keep the original four prompt conditions. Every reused provider call must
match the original request hash before its output is returned. A safe early
commit can end a turn sooner. Never predict what a fresh model would do.
"""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import bench
from campaign import manifest,sha
import decision_round
from intake_score import judge
from replay import Replayer
from round_score import checked


def run(source,path):
    sys.path[:0] = [str(source),str(source/"modules")]
    from mind_dialog import Workbench
    import mind_intake
    from seed_guard import require_seed_digest
    fixture = (source/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    meta = manifest(source,decision_round.FILES,True)
    rows = checked(path)
    frames = {c["id"]:c for c in decision_round.cases()}
    current = Workbench.start

    def historical_prompt(desk,*a,**kw):
        # Reconstruct the experiment's base text before applying its normal
        # randomised condition. No expected answer, cases or labels supplied.
        messages,tools = current(desk,*a,**kw)
        text = messages[0]["content"]
        if desk.capture and mind_intake.demonstrations(desk.text):
            old = mind_intake.demonstrations(desk.text)
            new = mind_intake.demonstrations(desk.text,one=True)
            if not text.endswith(new):
                raise ValueError("cannot reconstruct initial exposure")
            text = text[:-len(new)]
            marker = "\n复盘请区分事实"
            messages[0]["content"] = (text.replace(marker,old+marker,1) if marker in text else text+old)
        return messages,tools

    changed = []
    old_calls = new_calls = before = after = 0
    for row in rows:
        runner = Replayer(row,False)
        case = frames[row["id"]]
        with patch.object(bench,"transport",runner.transport),patch.object(Workbench,"start",historical_prompt):
            result = decision_round.trial(SimpleNamespace(),case,row["arm"],fixture)
        if runner.failure:
            raise runner.failure
        if (result["before"]!=row["before"] or result["features"]["hash"]!=row["features"]["hash"] or
                not 0<runner.i<=len(row["calls"])):
            raise ValueError("different starting state or wrong request")
        old_calls += len(row["calls"])
        new_calls += runner.i
        before += int(not row["errors"])
        current_errors = judge(result,case)
        after += int(not current_errors)
        fields = ("after","receipt","status","reply","pending","accepted","approvedReceipt","error")
        if runner.i==len(row["calls"]) and all(row[k]==result[k] for k in fields):
            continue
        offer = (result["receipt"] or {}).get("dateChoice")
        if (not offer or current_errors or result["after"]["items"][-1]["due_at"] is not None or
                offer["actionId"]!=result["after"]["actions"][-1]["id"] or
                offer["itemId"]!=result["after"]["items"][-1]["id"] or
                offer["day"] not in offer["draft"]):
            raise ValueError("unexpected effect on "+row["id"])
        changed.append({"id":row["id"],"arm":row["arm"],"trial":row["trial"],"date":offer["day"],
                        "receipt":result["receipt"],"reply":result["reply"],"initialErrors":row["errors"]})
    if manifest(source,decision_round.FILES,True)!=meta:
        raise ValueError("source changed")
    return dict(runtime=meta,inputs=sha(path),count=len(rows),changed=changed,oldCalls=old_calls,
                exactReusedCalls=new_calls,strictBefore=before,strictAfter=after)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--trials",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    data = run(args.source.resolve(),args.trials)
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2)
    print({k:v for k,v in data.items() if type(v) is int},"changed",len(data["changed"]))
