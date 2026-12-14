"""Repeated visits to the same real queue, crossing manual changes and consent.

No case or judge text is passed to the model other than the stated synthetic
user input and the app's own evidence. One database per story and repetition.
"""
import argparse
import contextlib
import datetime as dt
import json
from pathlib import Path
import sys
from unittest.mock import patch

from bench import HERE,Clock,prepare
from campaign import manifest,sha
import visits

ORIGINAL = visits.manual


def initialise(b,setup):
    from service import uid
    refs = prepare(b,setup)
    for i,(goal,criterion) in enumerate(setup["evidence"]):
        b.command("editItem",dict(itemId=refs[f"i{i}"]["id"],outcome=goal),uid(),b.rev())
        b.command("editAction",dict(actionId=refs[f"a{i}"]["id"],completionCriterion=criterion),uid(),b.rev())
    return refs


def change(b,refs,action,native,*,same=False):
    from service import uid
    stamp = Clock.instant
    day,kind,ref,val = action
    if kind=="itemTitle":
        b.command("editItem",dict(itemId=refs[ref]["id"],title=val),uid(),b.rev())
    else:
        ORIGINAL(b,refs,action,native)
    if same:
        # visits advances one second between edits. Multiple actions may be
        # recorded in the same clock tick, where wall time cannot sort them.
        Clock.instant = stamp-dt.timedelta(seconds=1)


def order(repeats):
    samples = json.loads((HERE/"followthrough.json").read_text(encoding="utf-8"))
    return [(i+1,c) for i in range(repeats) for c in (reversed(samples) if i%2 else samples)]


def sources():
    return {k:sha(HERE/k) for k in ("followthrough.py","visits.py")}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--resume",action="store_true")
    p.add_argument("--repeats",type=int,choices=(1,2,3),default=2)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--luna",action="store_true")
    args = p.parse_args()
    root = args.source.resolve()
    args.native_progress = True
    sys.path[:0] = [str(root),str(root/"modules")]
    from luna import Codex
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    def metadata():
        return dict(manifest(root,["followthrough"],args.luna),study=sources(),repeats=args.repeats)
    meta = metadata()
    schedule = order(args.repeats)
    done = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            old = json.loads(line)
            n,c = schedule[done]
            if old["meta"]!=meta or (old["trial"],old["id"])!=(n,c["id"]):
                p.error("trial changed")
            done += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with patch.object(visits,"prepare",initialise), (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for n,c in schedule[done:]:
            def manual(*a,**kw):
                return change(*a,**kw,same=c.get("sameTick",False))
            with patch.object(visits,"manual",manual):
                result = visits.run(c,args,fixture)
            stream.write(json.dumps(dict(meta=meta,trial=n,**result),ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()
    if metadata()!=meta:
        raise ValueError("source changed")


if __name__=="__main__":
    main()
