"""Single-variable behavioural probes through the real queue and the existing visit runner.

Only initial *synthetic* state varies. There is no proposed action, answer,
expected property or assessment in the text passed to the model.
"""
import argparse
import contextlib
import datetime as dt
import json
from pathlib import Path
import sys
from unittest.mock import patch

from bench import HERE, START, prepare
from campaign import manifest, sha
import visits


def setup_case(b,setup):
    from service import uid
    refs = prepare(b,setup)

    def command(name,**p):
        return b.command(name,p,uid(),b.rev())

    for name in setup.get("returned",()):
        ident = refs[name]["id"]
        (unit,) = b.c.execute("SELECT unit_id FROM plan_unit_actions WHERE action_id=? AND active=1",
                              (ident,)).fetchone()
        command("unschedule",unitId=unit)
    for scope,method in setup.get("methods",()):
        command("setMethod",scope=scope,key="起手",content=method)
    for scope,fact,days in setup.get("conditions",()):
        end = (START+dt.timedelta(days=days)).astimezone(dt.timezone(dt.timedelta(hours=8)))
        until = end.replace(hour=0,minute=0,second=0).isoformat()
        command("setKnowledge",scope=scope,kind="context",content=fact,validUntil=until)
    for i,(name,scope) in enumerate(setup.get("links",())):
        item = command("createItem",title=name,methodScope=scope)["itemId"]
        refs["link"+str(i)] = {"type":"item","id":item}
    return refs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--suite",choices=("returns","conditions"),required=True)
    parser.add_argument("--repeats",type=int,choices=(1,2,3,4),default=1)
    parser.add_argument("--resume",action="store_true")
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
    corpus = json.loads((HERE/(args.suite+".json")).read_text(encoding="utf-8"))
    meta = manifest(root,[args.suite],args.luna)
    meta.update(visits=sha(HERE/"visits.py"),driver=sha(HERE/"probes.py"),repeats=args.repeats)
    order = [(r+1,c) for r in range(args.repeats) for c in (reversed(corpus) if r%2 else corpus)]
    done = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            old = json.loads(line)
            trial,case = order[done]
            if old["meta"]!=meta or (old["trial"],old["id"])!=(trial,case["id"]):
                parser.error("runtime, fixture, trial or verifier changed")
            done += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with patch.object(visits,"prepare",setup_case), (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for trial,case in order[done:]:
            result = visits.run(case,args,fixture)
            stream.write(json.dumps(dict(meta=meta,trial=trial,**result),ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()


if __name__=="__main__":
    main()
