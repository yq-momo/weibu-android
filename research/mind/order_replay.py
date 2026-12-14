"""Offline routing check. Reuse an inference only when its full request digest matches.

Re-run entire synthetic stories. One closed ordering question can be answered
without the original provider. Its ground truth is derived from fixture commands,
never from a stored assistant answer or the new renderer.
"""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import campaign
import continuity
import followthrough as study
from followthrough_score import checked
from replay import Replayer
import visits


def check_direct(actions,request,actual,original):
    key, = request["refs"]
    if request["mode"]!="read" or not key.startswith("a") or not request.get("key"):
        raise ValueError("not a closed action read")
    item = "i"+key[1:]
    sequence = [step for step in actions if (step[1]=="progress" and step[2]==item)
                or (step[1] in ("complete","undoComplete") and step[2]==key)]
    progress = max(i for i,e in enumerate(sequence) if e[1]=="progress")
    toggle = max(i for i,e in enumerate(sequence) if e[1]!="progress")
    if sequence[toggle][1]!="complete" or not sequence[progress][3]:
        raise ValueError("not applicable")
    expected = "先更新事项进展，后勾选行动" if progress<toggle else "先勾选行动，后更新事项进展"
    card = actual["receipt"]
    if (actual["calls"] or not actual["settled"] or actual["pending"] or actual["status"]!="succeeded" or
            actual["error"] or actual["before"]!=actual["after"] or actual["before"]!=original["before"]
            or actual["input"]!=request["say"] or not actual["reply"].startswith(expected+"。")
            or card.get("local")!="order" or card["resultCheck"]["order"]!=expected):
        raise ValueError("unverified shortcut")
    return expected


def inspect(path,source):
    from seed_guard import require_seed_digest
    fixture = (source/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    checked(path)
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    result = dict(input=campaign.sha(path),meta=campaign.manifest(source,[],False),direct={},
                  originalCalls=0,reusedCalls=0,unchangedTurns=0)
    for row,(n,case) in zip(rows,study.order(2),strict=True):
        turn = 0
        actions = []

        def manual(*a,**kw):
            return study.change(*a,**kw,same=case.get("sameTick",False))

        def transaction(db,b,args,q,refs,ident):
            nonlocal turn
            actions.extend(q.get("before",[]))
            expected = row["turns"][turn]
            key = str(n)+"-"+case["id"]+"-"+q["key"]
            play = Replayer(expected,False)
            with patch.object(continuity,"transport",play.transport):
                current = continuity.transaction(db,b,args,q,refs,ident)
            if play.failure:
                raise ValueError("new inference required at "+key) from play.failure
            result["originalCalls"] += len(expected["calls"])
            result["reusedCalls"] += len(current["calls"])
            if not current["calls"]:
                result["direct"][key] = check_direct(actions,q,current,expected)
            else:
                if current!={k:v for k,v in expected.items() if k!="seconds"}:
                    raise ValueError("outcome changed "+key)
                result["unchangedTurns"] += 1
            turn += 1
            return current
        with patch.object(visits,"manual",manual),patch.object(visits,"prepare",study.initialise), \
                patch.object(visits,"transaction",transaction):
            visits.run(case,SimpleNamespace(native_progress=True),fixture)
        if turn!=len(case["turns"]):
            raise ValueError("incomplete replay")
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    result = inspect(args.original,root)
    print(len(result["direct"]),result["unchangedTurns"],result["originalCalls"],result["reusedCalls"])
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2,ensure_ascii=False)
        stream.write("\n")
