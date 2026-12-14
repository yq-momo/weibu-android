"""Test historical estimate retrieval against a synthetic journal of direct user operations."""
import argparse
import contextlib
import datetime as dt
import json
from pathlib import Path
import sys
from unittest.mock import patch

from bench import Clock,HERE,START
from campaign import manifest,sha
import visits


def prepare(b,setup):
    from service import uid
    def apply(kind,**values):
        return b.command(kind,values,uid(),b.rev())

    def add(variant=None,minutes=None):
        title = setup["title"]
        item = apply("createItem",title=setup["item"] if variant!="different-item" else "设备租赁",
                     methodScope="客场" if variant=="scope" else "本地")["itemId"]
        action = dict(title=title,minutes=minutes,completionCriterion="核对一轮")
        if variant=="renamed":
            action.update(title="复查展台灯泡")
        if variant=="different-title":
            action.update(title="核对五十份餐单")
        if variant=="different-criterion":
            action.update(completionCriterion="另给每一位顾客打电话确认")
        a, = apply("decompose",itemId=item,actions=[action])["actionIds"]
        return item,a

    for n,row in enumerate(setup["history"]):
        day,value = row[:2]
        variant = row[2] if len(row)>2 else ""
        Clock.instant = START+dt.timedelta(days=day,minutes=n)
        _,a = add(variant,value if variant=="initial" else None)
        if variant=="twice":
            apply("editAction",actionId=a,minutes=55)
        if variant!="initial":
            apply("editAction",actionId=a,minutes=value)
        if variant=="renamed":
            apply("editAction",actionId=a,title=setup["title"])
        if variant!="pending":
            apply("complete",actionId=a)
        if variant=="undo":
            apply("undoComplete",actionId=a)
    Clock.instant = START
    i,a = add()
    return dict(i0={"type":"item","id":i},a0={"type":"action","id":a})


def schedule(repeats):
    cases = json.loads((HERE/"reference.json").read_text(encoding="utf-8"))
    return [(r+1,c) for r in range(repeats) for c in (reversed(cases) if r%2 else cases)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--repeats",type=int,choices=(1,2,3),default=2)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--luna",action="store_true")
    args = parser.parse_args()
    args.native_progress = True
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from luna import Codex
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    meta = manifest(root,["reference"],args.luna)
    meta.update(visits=sha(HERE/"visits.py"),driver=sha(Path(__file__)),repeats=args.repeats)
    order = schedule(args.repeats)
    done = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            t,c = order[done]
            old = json.loads(line)
            if old["meta"]!=meta or (old["trial"],old["id"])!=(t,c["id"]):
                parser.error("changed trial")
            done += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with patch.object(visits,"prepare",prepare), (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for trial,case in order[done:]:
            result = visits.run(case,args,fixture)
            stream.write(json.dumps(dict(meta=meta,trial=trial,**result),ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()


if __name__=="__main__":
    main()
