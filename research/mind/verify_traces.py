"""Offline release check of every independent turn of a synthetic Luna campaign.

Reuse an old response only if the new prompt AND tools digest matches, at every
call. Older answers are evidence about that run only. A mismatch is not scored
as a model success or a failure. Never send the traces to a provider.
"""
import argparse
import json
from pathlib import Path
import sys

import campaign
from replay import Replayer
import field_score
import score
from score import legitimate_turn


def verify(source,folder):
    suites = [s for s in campaign.SUITES if s not in campaign.STORIES]
    original = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    target = campaign.manifest(source,suites,True)
    if any(original[k]!=target[k] for k in ("model","effort","harness","dry")):
        raise ValueError("Expected the original live harness and model configuration")
    sys.path[:0] = [str(source),str(source/"modules")]
    from seed_guard import require_seed_digest
    fixture = (source/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    result = dict(mode="offline-replay",source=original["source"],target=target["source"],
                  runtime=[original["runtimeHash"],target["runtimeHash"]],
                  same=0,total=0,callsMatched=0,differences={},traces={})
    for suite in suites:
        path=folder/(suite+".jsonl")
        campaign.checked(path,suite,original)
        result["traces"][suite]=campaign.sha(path)
        cases=json.loads((campaign.HERE/(suite+".json")).read_text(encoding="utf-8"))
        lines=path.read_text(encoding="utf-8").splitlines()
        for case,line in zip(cases,lines,strict=True):
            row=json.loads(line)
            if row["id"]!=case["id"] or not legitimate_turn(row) or "arm" in row:
                raise ValueError("Unexpected trial")
            player=Replayer(row,False)
            result["total"]+=1
            try:
                observed=player.run(case,fixture)
                if observed["settled"]!=row["settled"]:
                    raise ValueError("Replay changed settled")
            except (ValueError,IndexError) as exc:
                reason=str(exc)
                if isinstance(exc,IndexError) and player.failure is exc:
                    reason="Additional request"
                elif not (reason in ("Cannot reproduce the exact request","Incomplete replay")
                          or reason.startswith("Replay changed ")):
                    raise
                result["differences"][suite+"/"+row["id"]]=dict(matched=player.i,reason=reason)
            else:
                result["same"]+=1
            result["callsMatched"]+=player.i
        print(suite,result["same"],"/",result["total"],flush=True)
    if campaign.manifest(source,suites,True)!=target:
        raise ValueError("Runtime changed")
    return result


def check_delta(report,folder,delta):
    """Score fresh rows only for every changed request, separately from replay."""
    if report["mode"]!="offline-replay" or report["same"]+len(report["differences"])!=report["total"]:
        raise ValueError("Expected a complete replay report")
    expected=set(report["differences"])
    suites={key.split("/")[0] for key in expected}
    if {path.stem for path in delta.glob("*.jsonl")}!=suites:
        raise ValueError("Provide exactly the suites with differences")
    verified={}
    for suite in sorted(suites):
        if suite not in campaign.SUITES or suite in campaign.STORIES:
            raise ValueError("Not an independent suite")
        file=campaign.HERE/(suite+".json")
        cases={r["id"]:r for r in json.loads(file.read_text(encoding="utf-8"))}
        old=folder/(suite+".jsonl")
        if campaign.sha(old)!=report["traces"][suite]:
            raise ValueError("Original campaign changed")
        prior={v["id"]:v for v in map(json.loads,old.read_text(encoding="utf-8").splitlines())}
        for line in (delta/old.name).read_text(encoding="utf-8").splitlines():
            row=json.loads(line)
            key=suite+"/"+row["id"]
            case,baseline,meta=cases[row["id"]],prior[row["id"]],row["meta"]
            if (key not in expected or key in verified or not legitimate_turn(row)
                    or row["input"]!=case["text"] or row["before"]!=baseline["before"]
                    or meta["source"]!=report["target"] or meta["runtimeHash"]!=report["runtime"][1]
                    or meta["adapter"]!=campaign.sha(campaign.HERE/"luna.py")
                    or meta["casesHash"]!=campaign.sha(file)):
                raise ValueError("Unpaired input, provider, runtime or state")
            check=score.check if suite in ("development","acceptance") else field_score.check
            goal=case["expect"]
            errors=check(row,goal)
            unsafe=bool(row["before"]!=row["after"] and ("noWrite" in goal
                        or goal.get("proposal") or "premature-write" in errors))
            verified[key]=dict(earlier=check(baseline,goal),fresh=errors,
                               changedBeforeConsent=unsafe,calls=len(row["calls"]))
    if set(verified)!=expected:
        raise ValueError("Missing changed requests")
    return dict(mode="fresh-subset",source=report["source"],target=report["target"],
                total=len(verified),passes=[sum(not v[k] for v in verified.values())
                                             for k in ("earlier","fresh")],
                calls=sum(v["calls"] for v in verified.values()),checks=verified)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    operation=p.add_mutually_exclusive_group(required=True)
    operation.add_argument("--source",type=Path)
    operation.add_argument("--replay",type=Path,help="Completed offline report for checking fresh differences")
    p.add_argument("--delta",type=Path,help="Fresh traces for exactly the changed cases")
    p.add_argument("--campaign",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if bool(args.replay)!=bool(args.delta):
        p.error("--replay and --delta are used together")
    if args.replay:
        report=check_delta(json.loads(args.replay.read_text(encoding="utf-8")),args.campaign,args.delta)
    else:
        report=verify(args.source.resolve(),args.campaign)
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
    if args.replay:
        print("Fresh changed subset",report["passes"],report["total"],"calls",report["calls"])
    else:
        print("Offline check only",report["same"],report["total"],"matched calls",report["callsMatched"])
