"""Offline intervention on frozen GPT outputs, with exact replay before comparison.

Change one invariant only: a single feasible proposal can advance to validation
even when the experimental search asked for two. Keep every permission check.
No request to a model, no completion invented to rescue an invalid proposal.
"""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import bench
from campaign import manifest,sha
import decision_score
import decision_search as search
from intake_score import judge
from replay import Replayer


def fallback(raw):
    options = raw.get("options")
    if raw.get("aim") in search.SIGNALS and isinstance(options,list) and len(options)==1:
        # On a singleton the ordering is immaterial. Reuse all the validations
        # for an existing one-element list without changing an action field.
        return original(dict(raw,aim="fixed"))
    return original(raw)


original = search.select


def replay(row,case,fixture,single):
    engine = Replayer(row,False)
    selector = fallback if single else original
    with patch.object(bench,"transport",engine.transport),patch.object(search,"select",selector):
        result = search.test_case(case,"rank",SimpleNamespace(),fixture)
    if engine.failure:
        if single and engine.i>0 and str(engine.failure)=="Cannot reproduce the exact request":
            # A new validation result calls for a different repair. Old text is
            # not valid evidence here. Count as unresolved in the lower bound.
            return None
        raise engine.failure
    if not single:
        if engine.i!=len(row["calls"]):
            raise ValueError("missing original requests")
        for field in ("before","after","status","error","reply","receipt","pending","approvedReceipt","accepted"):
            if result[field]!=row[field]:
                raise ValueError("state mismatch "+row["id"]+" "+field)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial",type=Path)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    cases = {c["id"]:c for c in json.loads((bench.HERE/"decisions.json").read_text(encoding="utf-8"))}
    m = manifest(root,["decisions"],True)
    rows = [r for r in decision_score.load(args.trial) if r["arm"]=="rank"]
    if any(any(row["meta"][k]!=v for k,v in m.items()) for row in rows):
        raise ValueError("use the original runtime")
    ledger = []
    for row in rows:
        name = row["id"]
        case = cases[name]
        replay(row,case,fixture,False)
        after = replay(row,case,fixture,True)
        if after is None:
            ledger.append(dict(id=name,trial=row["trial"],original=row["errors"],errors=["different-repair"],
                               used=1,available=len(row["calls"]),changed=None,cards=[]))
            continue
        ledger.append(dict(id=name,trial=row["trial"],original=row["errors"],errors=judge(after,case),
                           used=len(after["calls"]),available=len(row["calls"]),
                           changed=row["after"]!=after["after"],cards=(after["receipt"] or {}).get("cards",[])))
    stats = dict(n=len(rows),strict=sum(not r["original"] for r in ledger),
                 fallback=sum(not r["errors"] for r in ledger),
                 lost=sum(not r["original"] and bool(r["errors"]) for r in ledger),
                 unresolved=sum(r["changed"] is None for r in ledger),
                 used=sum(r["used"] for r in ledger),available=sum(r["available"] for r in ledger))
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(dict(summary=stats,rows=ledger,input=sha(args.trial),source=m),stream,indent=2,ensure_ascii=False)
    print(stats)


if __name__=="__main__":
    main()
