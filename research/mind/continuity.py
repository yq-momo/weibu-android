"""Seven synthetic conversations, one actual database per story.

Advance the injected clock as directed. When the queue cannot process a turn, record
the failure and have the simulated user cancel it so later attempts stay observable.
Do not silently recreate a missing prerequisite after a failed dialogue turn.
"""
import argparse
import contextlib
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from bench import HERE, START, Clock, deterministic, prepare, state, transport


def facts(b):
    snapshot = state(b)
    if b.c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mind_calendar_facts'").fetchone():
        from mind_calendar import annotate
        snapshot["events"] = b.rows("SELECT id,title,starts_at,ends_at,timezone,status FROM calendar_events ORDER BY rowid")
        annotate(b.c, snapshot["events"])
    return snapshot


def transaction(db, b, args, turn, refs, ident):
    from service import uid
    from chat_queue import step, submit, history
    for k, ref in turn.get("do", []):
        b.command(k, {"actionId":refs[ref]["id"]}, uid(), b.rev())
    for ref, title in turn.get("userRename", []):
        b.command("editAction",{"actionId":refs[ref]["id"],"title":title},uid(),b.rev())
    before = facts(b)
    context = {"source":"business","page":"today"}
    if "entry" in turn:
        context["entry"] = {"type":turn["entry"], "kind":"period"}
    job = submit(db, {"requestId":ident, "text":turn["say"], "context":context,
                      "conversationId":turn.get("conversation","main"),
                      "refs":[refs[k] for k in turn.get("refs",[])]})["jobId"]
    calls = []
    provider, dialogue = transport(args, calls)
    settled = step(db, provider)
    if dialogue:
        dialogue.finish()

    def response():
        return next(m for m in history(db)["messages"] if m["jobId"] == job)

    msg = response()
    pending = b.pending_approvals()
    interim = facts(b)
    decision = None
    reply = msg
    if pending:
        if len(pending)!=1 or pending[0]["id"]!=job:
            raise RuntimeError("unrelated pending proposal")
        try:
            decision = b.resolve_approval(job, turn.get("decide")=="accept", b.rev())["status"]
        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            decision = type(exc).__name__
            b.resolve_approval(job, False, b.rev())
        reply = response()
    elif msg["status"]!="succeeded":
        b.cancel_chat_job(job)
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
    return {"id":ident, "recordedAt":msg["recordedAt"], "input":turn["say"], "settled":settled,
            "status":msg["status"], "error":msg.get("errorCode"), "before":before,
            "interim":interim if pending else None, "pending":pending, "after":facts(b),
            "decision":decision, "reply":reply["reply"], "receipt":reply.get("receipt"), "calls":calls}


def discussion_fixture(db, b, history):
    """Controlled prior exchanges for mirror.json, identical for both runtimes.

    Only these *past* answers are scripted. Enter through the legacy queue shared
    by both builds and direct editor commands. The reflection uses real inference.
    """
    from service import uid
    import chat_queue
    for i, event in enumerate(history):
        Clock.instant = START + dt.timedelta(days=event.get("day",0),minutes=i*2)
        title = event.get("title")
        commands = []
        if title:
            minutes = event["minutes"]
            commands = [{"type":"createItem","as":"i","payload":{"title":title}},
                        {"type":"decompose","as":"a","payload":{"itemId":"i",
                         "actions":[{"title":title,"minutes":minutes}]}}]
        previous = {"commands":commands,"reason":"按用户本次要求处理",
                    "reply":event.get("reply",f"记下了「{title}」。")}
        message = {"content":None,"tool_calls":[{"type":"function","id":"previous",
                   "function":{"name":"apply_changes","arguments":json.dumps(previous,ensure_ascii=False)}}]}
        text = event.get("say") or f"帮我记一件事，{title}，预计 {minutes} 分钟。"
        job = chat_queue.submit(db,{"requestId":uid(),"text":text,"refs":[],"conversationId":"main",
                              "context":{"source":"business","page":"today"}})["jobId"]
        chat_queue.step(db,lambda messages,tools: message)
        got = next(r for r in chat_queue.history(db)["messages"] if r["jobId"]==job)
        assert got["status"]=="succeeded" and not b.pending_approvals(),got["status"]
        if title:
            ident,current = b.c.execute("SELECT id,estimated_minutes FROM actions WHERE title=?",(title,)).fetchone()
            assert current==minutes
            if "editDay" in event:
                Clock.instant = START + dt.timedelta(days=event["editDay"],minutes=60+i*2)
            for changed in event.get("edits",[]):
                b.command("editAction",{"actionId":ident,"minutes":changed},uid(),b.rev())
            for cmd in event.get("execution",[]):
                b.command(cmd,{"actionId":ident},uid(),b.rev())


def story(story, args, fixture):
    from chat_queue import init_queue
    from gateway import GatewayBusiness, init_db
    from seed_guard import require_empty_seed
    records = []
    with deterministic("continuity/"+story["id"]), tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / "fiction.sqlite"
        db.write_bytes(fixture)
        require_empty_seed(db)
        init_db(db)
        init_queue(db)
        b = GatewayBusiness(db)
        try:
            setup = story["setup"]
            if "volume" in setup:
                setup = {"items":[[f"老照片第{i}册",f"核对第{i}册索引",15,i%5]
                                  for i in range(1,1+setup["volume"])] +
                                  [["南塔碑记","核对南塔铭牌上的年代",30,None]]}
            refs = prepare(b, setup)
            if setup.get("history"):
                discussion_fixture(db,b,setup["history"])
            if setup.get("scopeNoise"):
                from service import uid
                for i in range(setup["scopeNoise"]):
                    b.command("setMethod",{"scope":f"专题{i:03d}","key":"起步",
                        "content":f"打开图纸，核对第{i+1}段的颜色代号。"},uid(),b.rev())
            for n, turn in enumerate(story["turns"], 1):
                instant = START + dt.timedelta(days=turn.get("day",0), minutes=n*5)
                assert instant>=Clock.instant, "simulation clock moved backwards"
                Clock.instant = instant
                ident = story["id"] + "-" + str(n)
                t = time.monotonic()
                record = transaction(db, b, args, turn, refs, ident)
                record["seconds"] = round(time.monotonic()-t,3)
                print(ident, record["status"], record["decision"], len(record["calls"]),
                      record["seconds"], (record["reply"] or "")[:70].replace("\n"," "), flush=True)
                records.append(record)
        finally:
            b.c.close()
    return records


def file_hash(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE.parents[1])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=HERE/"continuity.json")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--resume", action="store_true", help="Continue after completed stories")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry", action="store_true")
    mode.add_argument("--luna", action="store_true")
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root), str(root/"modules")]
    from seed_guard import require_seed_digest
    from luna import Codex, MODEL, EFFORT
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
        if set(args.only) != {c["id"] for c in cases}:
            parser.error("unrecognized story id")
    revision = subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    modules = sorted((root/"modules").glob("*.py")) + [root/"server.py"]
    meta = {"source":revision, "runtimeHash":hashlib.sha256(b"".join(
        p.name.encode()+b"\0"+p.read_bytes().replace(b"\r\n",b"\n") for p in modules)).hexdigest(),
        "casesHash":file_hash(args.cases), "model":MODEL, "dry":args.dry, "effort":EFFORT,
        "harness":{f:file_hash(HERE/f) for f in ("continuity.py","bench.py","luna.py")}}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            prev = json.loads(line)
            if prev["meta"]!=meta or prev["id"] in done:
                parser.error("runtime, corpus, settings or ID mismatch")
            done.add(prev["id"])
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x", encoding="utf-8", newline="\n") as stream:
        args.host = host
        for case in cases:
            if case["id"] not in done:
                line = {"id":case["id"], "meta":meta, "turns":story(case,args,fixture)}
                stream.write(json.dumps(line, ensure_ascii=False, separators=(",",":"))+"\n")
                stream.flush()


if __name__ == "__main__":
    main()
