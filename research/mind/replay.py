"""Offline counterfactual: suppress exactly the one retry after a rejected proposal.

First replay the original, comparing exact request digests, outputs, successful
receipts, approval results and database states. No generated text in the ablated
arm. It can only stop at the first rejected final proposal. Never load user logs.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import bench
import campaign
import field_score
from luna import MODEL, compact, digest
import score


class Replayer:
    def __init__(self,row,skip):
        self.row = row
        self.skip = skip
        self.i = 0
        self.failure = None
        self.rejected = None

    def transport(self,args,calls):
        from gateway import Model
        def invoke(messages,tools,timeout,**kw):
            try:
                trace = self.row["calls"][self.i]
                if trace["requestHash"]!=digest(compact({"messages":messages,"tools":tools})):
                    raise ValueError("Cannot reproduce the exact request")
                last = messages[-1]
                # A read tool may return plain text. Only structured tool
                # results can be a rejected proposal. The digest above still
                # compares the entire request, including plain results.
                if last.get("role")=="tool" and last["content"].lstrip().startswith("{"):
                    body = json.loads(last["content"])
                    if isinstance(body,dict) and body.get("executed") is False and body.get("issue"):
                        self.rejected = body["issue"]
                        if self.skip:
                            # The production loop's normal invalid/empty result branch.
                            # No write. The same outcome as running out of repair budget.
                            return {"content":""}
                calls.append(trace)
                self.i += 1
                return copy.deepcopy(trace["output"])
            except Exception as exc:
                self.failure = exc
                raise
        provider = Model("https://synthetic.invalid/v1/chat/completions",MODEL,"test-placeholder")
        provider._request = invoke
        return provider,None

    def run(self,case,fixture):
        from mind_dialog import Workbench
        original = Workbench._context
        def context(desk):
            d = original(desk)
            if self.row.get("arm")=="on-demand":
                d.pop("optionalPlan",None)
            return d
        with patch.object(bench,"transport",self.transport),patch.object(Workbench,"_context",context):
            result = bench.run(SimpleNamespace(),case,fixture)
        if self.failure:
            raise self.failure
        if self.rejected is None or not self.skip:
            if self.i!=len(self.row["calls"]):
                raise ValueError("Incomplete replay")
            for k in ("before","after","receipt","status","reply","pending","accepted","approvedReceipt","error"):
                if self.row[k]!=result[k]:
                    raise ValueError("Replay changed "+k)
        elif result["pending"] or result["before"]!=result["after"]:
            raise ValueError("Unexpected proposal or mutation")
        result["meta"]=self.row["meta"]
        return result


def inspect(source, paths):
    sys.path[:0] = [str(source),str(source/"modules")]
    from seed_guard import require_seed_digest
    fixture = (source/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    config = campaign.manifest(source,[],True)
    rows,details=0,[]
    outputs = {}
    for file in paths:
        outputs[file.name]=campaign.sha(file)
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            meta = row["meta"]
            family = row.get("family",file.stem)
            if family not in set(campaign.SUITES)-campaign.STORIES:
                raise ValueError("Supply one-turn campaign files or ablate.py trials only")
            corpus = campaign.HERE/(family+".json")
            fingerprint = meta.get("casesHash") or meta["cases"][family]
            if (campaign.sha(corpus)!=fingerprint or config["runtimeHash"]!=meta["runtimeHash"]
                    or not score.legitimate_turn(row) or config["source"]!=meta["source"]):
                raise ValueError("Requires a matching clean runtime and original live run")
            case, = [c for c in json.loads(corpus.read_text(encoding="utf-8")) if c["id"]==row["id"]]
            if row["input"]!=case["text"]:
                raise ValueError("Bad case")
            rows+=1
            # No proposal followed by another request => no possible effect of removing a repair.
            if not any(t["function"]["name"] in ("apply_changes","record_task")
                       for call in row["calls"][:-1] for t in call.get("output",{}).get("tool_calls",[])):
                continue
            previous = Replayer(row,False)
            actual = previous.run(case,fixture)
            if not previous.rejected:
                raise ValueError("Unidentified followup to final proposal")
            reject = Replayer(row,True)
            stopped = reject.run(case,fixture)
            if previous.rejected!=reject.rejected:
                raise ValueError("Rejection changed")
            judge = score.check if family in ("development","acceptance") else field_score.check
            details.append({"id":family+"/"+row["id"],"arm":row.get("arm"),"trial":row.get("trial"),
                "issue":previous.rejected,"withRepair":judge(actual,case["expect"]),
                "firstAttemptOnly":judge(stopped,case["expect"]),
                "extraCalls":len(actual["calls"])-len(stopped["calls"]),
                "wrote":actual["before"]!=actual["after"],"approval":bool(actual["pending"])})
    return {"source":config["source"],"files":outputs,"total":rows,"triggers":len(details),
            "gains":sum(not d["withRepair"] and bool(d["firstAttemptOnly"]) for d in details),
            "losses":sum(not d["firstAttemptOnly"] and bool(d["withRepair"]) for d in details),
            "calls":sum(d["extraCalls"] for d in details),"details":details}


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("files",nargs="+",type=Path)
    args=p.parse_args()
    result=inspect(args.source.resolve(),args.files)
    print({k:v for k,v in result.items() if k not in ("files","details")})
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
