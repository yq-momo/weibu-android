"""Simulate returning to a real task after manual edits, job confirmations and gaps.

Both paired runs inject the same fictional progress, because the baseline has
the field but no direct editor. --native-progress separately exercises the
candidate's full command path. No model writes are simulated.
"""
import argparse
import contextlib
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import time

from bench import Clock, HERE, START, deterministic, prepare
from campaign import manifest, sha
from continuity import transaction


def manual(b, refs, change, native):
    from service import now, uid
    offset, op, ref, value = change
    assert Clock.instant.date() == START.date()+dt.timedelta(days=offset)
    target = refs[ref]["id"]

    def apply(name, **payload):
        b.command(name,payload,uid(),b.rev())

    if op=="progress":
        if native:
            apply("editItem",itemId=target,progress=value)
        else:
            with b.operation("user","fixtureProgress",uid()), b.tx():
                b.one("items",target)
                b.c.execute("UPDATE items SET progress=?,updated_at=? WHERE id=?",(value,now(),target))
                b.c.execute("UPDATE app_state SET revision=revision+1 WHERE id=1")
        assert b.one("items",target)["progress"]==value
    elif op=="move":
        [(unit,)] = b.c.execute("SELECT unit_id FROM plan_unit_actions WHERE action_id=? AND active=1",
                                (target,)).fetchall()
        day = START.date()+dt.timedelta(days=value)
        apply("moveUnit",unitId=unit,day=day.isoformat(),baseline=True)
    elif op=="rename":
        apply("editAction",actionId=target,title=value)
    elif op=="minutes":
        apply("editAction",actionId=target,minutes=value)
    elif op in ("complete","undoComplete"):
        apply(op,actionId=target)
    else:
        raise ValueError(op)


def run(case,args,fixture):
    from chat_queue import init_queue
    from gateway import GatewayBusiness, init_db
    from seed_guard import require_empty_seed
    turns = []
    with deterministic("visits/"+case["id"]), tempfile.TemporaryDirectory() as folder:
        db = Path(folder)/"fiction.sqlite"
        db.write_bytes(fixture)
        require_empty_seed(db)
        init_db(db)
        init_queue(db)
        b = GatewayBusiness(db)
        try:
            refs = prepare(b,case["setup"])
            for i, turn in enumerate(case["turns"],1):
                instant = START+dt.timedelta(days=turn["day"],minutes=i*5)
                assert instant>=Clock.instant
                Clock.instant = instant
                for step in turn.get("before",[]):
                    manual(b,refs,step,args.native_progress)
                    Clock.instant += dt.timedelta(seconds=1)
                start = time.monotonic()
                key = f"{case['id']}-{i}"
                record = transaction(db,b,args,turn,refs,key)
                record["seconds"] = round(time.monotonic()-start,3)
                print(key,record["status"],record["decision"],len(record["calls"]),flush=True)
                turns.append(record)
        finally:
            b.c.close()
    return {"id":case["id"],"turns":turns,"refs":refs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--native-progress",action="store_true")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--luna",action="store_true")
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from luna import Codex
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    cases = json.loads((HERE/"visits.json").read_text(encoding="utf-8"))
    meta = manifest(root,["visits"],args.luna)
    meta.update(nativeProgress=args.native_progress, driver=sha(HERE/"visits.py"))
    done = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            prev = json.loads(line)
            if (meta!=prev["meta"] or prev["id"]!=cases[done]["id"]
                    or [r["input"] for r in prev["turns"]]!=[r["say"] for r in cases[done]["turns"]]):
                parser.error("changed configuration, corpus or case order")
            done += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for case in cases[done:]:
            record = run(case,args,fixture)
            stream.write(json.dumps(dict(meta=meta,**record),ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()


if __name__=="__main__":
    main()
