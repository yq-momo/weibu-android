"""Verify the deployed single-step route against previously blinded live trials.

Requires exact model request(s), submitted outputs, receipts, approvals and
state. Never ask for a new answer, interpolate an unseen input or silently
discard an unmatched case. The route is chosen before reading any ratings.
"""
import argparse
import json
from pathlib import Path
import sys

from campaign import manifest,sha
import decision_round as exp
from paired_cases import compare
from replay import Replayer
from round_score import binding,checked


def run(source,path,folder):
    sys.path[:0] = [str(source),str(source/"modules")]
    from mind_intake import demonstrations
    from seed_guard import require_seed_digest
    fixture = (source/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    meta = manifest(source,exp.FILES,True)
    rows = checked(path)
    index = {(r["id"],r["trial"],r["arm"]):r for r in rows}
    used = {}
    for c in exp.cases():
        case = c["id"]
        routed = (index[case,1,"plain"]["features"]["capture"] and
                  bool(demonstrations(c["text"],one=True)))
        used[case] = "guide" if routed else "plain"
        for trial in (1,2):
            try:
                Replayer(index[case,trial,used[case]],False).run(c,fixture)
            except Exception as exc:
                raise ValueError(f"Failed exact replay {case} {trial}") from exc
    if json.loads((folder/"study.json").read_text(encoding="utf-8"))!=binding(path,folder):
        raise ValueError("changed inputs")
    revealed = json.loads((folder/"revealed.json").read_text(encoding="utf-8"))
    if revealed["hashes"]!={k:sha(folder/(k+".json")) for k in ("answers","ratings","key")}:
        raise ValueError("ratings changed")
    grades = revealed["questions"]
    mapping = json.loads((folder/"key.json").read_text(encoding="utf-8"))
    original = json.loads((folder/"ratings.json").read_text(encoding="utf-8"))
    if grades!={k:{arm:original[k]["ratings"][v] for v,arm in m.items()} for k,m in mapping.items()}:
        raise ValueError("different grade")
    def outcomes(case,arm):
        code = used[case] if arm=="product" else arm
        return [int(not index[case,t,code]["errors"] and grades[str(t)+"-"+case][code]==2) for t in (1,2)]
    def pairs(keys,left,right):
        return compare((outcomes(k,left),outcomes(k,right)) for k in keys)
    eligible = [k for k in used if index[k,1,"plain"]["features"]["capture"]]
    new = [k for k in eligible if index[k,1,"plain"]["transfer"]]
    transfer = [k for k in used if index[k,1,"plain"]["transfer"]]
    report = {"source":meta,"input":sha(path),"ratings":sha(folder/"ratings.json"),"route":used,
              "replayed":2*len(used),
              "reusedCalls":sum(len(index[k,t,used[k]]["calls"]) for k in used for t in (1,2)),
              "controls":pairs([k for k in used if k not in eligible],"plain","guide"),
              "plainVsRoute":pairs(used,"plain","product"),
              "transferVsRoute":pairs(transfer,"plain","product"),
              "exposed":pairs(eligible,"plain","guide"),"newExposed":pairs(new,"plain","guide"),
              "guideVsLabel":pairs(eligible,"guide","label"),"guideVsRank":pairs(eligible,"guide","rank")}
    if manifest(source,exp.FILES,True)!=meta:
        raise ValueError("runtime changed")
    return report


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--trials",type=Path,required=True)
    parser.add_argument("--masked",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    report = run(args.source.resolve(),args.trials,args.masked)
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2)
    print(report["replayed"],report["plainVsRoute"])
