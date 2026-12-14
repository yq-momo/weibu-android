"""Pair complete campaigns. Describe observed differences, never infer independent draws for a story."""
import argparse
import json
from pathlib import Path
from statistics import median

import campaign
import continuity_score
import field_score
import mirror_score
import score
import weeks_score


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(folder, suite, manifest):
    path = folder/(suite+".jsonl")
    corpus = campaign.HERE/(suite+".json")
    cases = read(corpus)
    if manifest["dry"] or manifest["model"]!="gpt-5.6-luna" or manifest["effort"]!="medium":
        raise ValueError("Requires a real Luna medium campaign")
    campaign.checked(path, suite, manifest)
    traces = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    details = {}
    if suite in campaign.STORIES:
        opts = {}
        if suite=="weeks":
            opts = dict(judge=weeks_score.judge,reads=continuity_score.READS|{"choose-one"})
        elif suite=="mirror":
            opts = dict(judge=mirror_score.check,reads={"evidence"})
        result = continuity_score.evaluate(path,{r["id"]:r for r in cases},manifest["cases"][suite],**opts)
        entries = {s["id"]:(s["ok"],s["unsafe"]) for s in result["checks"]}
        details["stories"] = result["complete"]
        turns = [t for t0 in traces for t in t0["turns"]]
        for t in turns:
            if not t["calls"]:
                receipt = t.get("receipt") or {}
                if not (suite=="mirror" and receipt.get("local")=="quiet" and
                        receipt.get("review",{}).get("rolling") and not t["pending"] and
                        t["before"]==t["after"] and t["status"]=="succeeded"):
                    raise ValueError(f"Unaudited local turn {t['id']}")
    elif suite in ("development","acceptance"):
        turns = traces
        table = score.evaluate(turns,cases)
        entries = {k:(v["pass"],v["businessChanged"] and (v["noWriteGoal"] or "premature-write" in v["errors"]))
                   for k,v in table.items()}
        details["errors"] = {k:v["errors"] for k,v in table.items() if v["errors"]}
    else:
        turns = traces
        table = field_score.evaluate(path,corpus)["cases"]
        entries = {k:(not v["errors"],v["directChange"] and (v["readOnly"] or "premature-write" in v["errors"]))
                   for k,v in table.items()}
        details["errors"] = {k:v["errors"] for k,v in table.items() if v["errors"]}
    return entries,turns,details


def observed_cost(turns):
    calls = [c for t in turns for c in t["calls"]]
    usage = {k:sum((c.get("usage") or {}).get(k,0) for c in calls)
             for k in ("prompt_tokens","cached_tokens","completion_tokens","reasoning_tokens")}
    seconds = sorted(t["seconds"] for t in turns)
    return dict(turns=len(turns),calls=len(calls),providerFailures=sum("output" not in c for c in calls),
                zeroCalls=sum(not t["calls"] for t in turns),
                offered=sum(bool(t["pending"]) for t in turns),
                medianSeconds=round(median(seconds),3),p90Seconds=seconds[(9*len(seconds)-1)//10],
                writtenBytes=sum(c.get("bytes",0) for c in calls),usage=usage)


def counts(a,b):
    if set(a)!=set(b):
        raise ValueError("Unpaired cases")
    wins = [k for k in a if not a[k][0] and b[k][0]]
    losses = [k for k in a if a[k][0] and not b[k][0]]
    return dict(total=len(a),passed=[sum(int(x[0]) for x in d.values()) for d in (a,b)],
                unexpectedChanges=[[k for k,v in d.items() if v[1]] for d in (a,b)],
                gained=wins,lost=losses,bothFail=[k for k in a if not a[k][0] and not b[k][0]])


def compare(a,b,*,standalone=False):
    runs = [a,b]
    ma,mb = [read(f/"manifest.json") for f in runs]
    if any(ma[k]!=mb[k] for k in ("cases","model","effort","harness")):
        raise ValueError("Cannot compare different harnesses, cases or model settings")
    suites = list(ma["cases"])
    if standalone:
        # Include the entire block of independent turns, even failures. Never
        # mix a prefix of a story with the scored independent cases.
        suites = [s for s in campaign.SUITES if s not in campaign.STORIES]
        if not set(suites) <= ma["cases"].keys():
            raise ValueError("Missing independent suite")
    result = {"source":[ma["source"],mb["source"]],"runtime":[ma["runtimeHash"],mb["runtimeHash"]],
              "model":ma["model"],"effort":ma["effort"],"suites":{},
              "scorers":{p.name:campaign.sha(p) for p in sorted(campaign.HERE.glob("*score.py"))}}
    if standalone:
        result["scope"] = "all-independent-turns"
        result["omitted"] = [s for s in ma["cases"] if s not in suites]
    seen = [{},{}]
    all_turns = [[],[]]
    for suite in suites:
        pair, costs, details = [], [], []
        for i,(path,manifest) in enumerate(zip(runs,[ma,mb])):
            table, turns, notes = evaluate(path,suite,manifest)
            pair.append(table)
            seen[i].update({suite+"/"+key:v for key,v in table.items()})
            all_turns[i].extend(turns)
            costs.append(observed_cost(turns))
            details.append(notes)
        result["suites"][suite] = {**counts(*pair),"cost":costs,"details":details}
    result["all"] = {**counts(*seen),"cost":[observed_cost(turns) for turns in all_turns]}
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("subject",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--standalone",action="store_true",help="Compare all independent suites without stories")
    args = parser.parse_args()
    result = compare(args.base,args.subject,standalone=args.standalone)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for s,d in result["suites"].items():
        print(s,d["passed"],d["total"],[len(d[k]) for k in ("gained","lost")])
    print("total",result["all"]["passed"],result["all"]["total"])
