"""Fixed 2 x 2 within-case intervention on focused context and decision examples.

Use --dry first, then --luna for approved synthetic trials. No changes to
tool implementations, edit limits, authority checks, transactions or receipts.
"""
import argparse
import contextlib
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

from bench import HERE, run
from campaign import manifest, sha
from luna import Codex

ARMS = ("full", "focus", "bare", "both")
# full = ordinary workbench with examples, focus = focused with examples,
# bare = ordinary without examples, both = focused without examples.
ORDERS = ((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))


def cases():
    return json.loads((HERE/"intake.json").read_text(encoding="utf-8"))


def schedule(repeats):
    for trial in range(repeats):
        for index,case in enumerate(cases()):
            order = ORDERS[index%4]
            for j in (reversed(order) if trial%2 else order):
                yield trial+1,case,ARMS[j]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--repeats",type=int,choices=(1,2,3,4),default=2)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--luna",action="store_true")
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest
    import mind_intake
    from mind_dialog import Workbench
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    config = manifest(root,["intake"],args.luna)
    meta = dict(config,driver=sha(Path(__file__)),repeats=args.repeats)
    trials = list(schedule(args.repeats))
    start_at = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            prev = json.loads(line)
            n,case,arm = trials[start_at]
            if (prev["meta"]!=meta or prev["id"]!=case["id"] or prev["arm"]!=arm
                    or prev["trial"]!=n or prev["input"]!=case["text"]):
                parser.error("changed trial, order, runner or runtime")
            start_at += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    eligible = mind_intake.independent
    examples = mind_intake.demonstrations
    initial = Workbench.start
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as output:
        args.host = host
        for n,case,arm in trials[start_at:]:
            features = {}
            def gate(desk,data):
                features["eligible"] = bool(eligible(desk,data))
                return features["eligible"] and arm in ("focus","both")

            def show(text):
                value = examples(text)
                features["canShow"] = bool(value)
                return value if arm in ("full","focus") else ""

            def start(*a,**kw):
                import hashlib
                messages,tools = initial(*a,**kw)
                binary = json.dumps([messages,tools],ensure_ascii=False,separators=(",",":")).encode()
                features["inputHash"] = hashlib.sha256(binary).hexdigest()
                features["inputBytes"] = len(binary)
                features["toolCount"] = len(tools)
                return messages,tools

            with patch.object(mind_intake,"independent",gate), \
                 patch.object(mind_intake,"demonstrations",show), \
                 patch.object(Workbench,"start",start):
                t = time.monotonic()
                row = run(args,case,fixture)
                elapsed = round(time.monotonic()-t,3)
            if "eligible" not in features or "canShow" not in features:
                raise ValueError("unavailable intervention")
            row.update(arm=arm,meta=meta,trial=n,features=features,seconds=elapsed)
            print(n,row["id"],arm,int(features["eligible"]),int(features["canShow"]),
                  features["toolCount"],len(row["calls"]),row["status"],flush=True)
            output.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
            output.flush()
    if manifest(root,["intake"],args.luna)!=config:
        raise ValueError("changed runtime")


if __name__=="__main__":
    main()
