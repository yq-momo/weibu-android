"""Synthetic end-state trials. Reuse the selected checkout's queue, business and actual tool loop.

Only the clock, fixture IDs and Codex test transport are replaced. No user database,
configuration, provider credentials, absolute remote URLs or replay of recorded answers.
See README for the separate end-state scorer, acceptance split and limitations.
"""
import argparse
import contextlib
import datetime as dt
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REAL = dt.datetime
START = REAL.fromisoformat("2030-04-08T01:00:00+00:00")  # Monday, 09:00 in Shanghai.


class Clock(REAL):
    instant = START

    @classmethod
    def now(cls, tz=None):
        cls.instant += dt.timedelta(milliseconds=10)
        return cls.instant.astimezone(tz) if tz else cls.instant.astimezone().replace(tzinfo=None)


def day(n=0):
    return (Clock.instant.date() + dt.timedelta(days=n)).isoformat()


@contextlib.contextmanager
def deterministic(case):
    Clock.instant = START
    count = itertools.count()
    def identifier():
        return uuid.uuid5(uuid.NAMESPACE_URL, "weibu-bench/" + case + "/" + str(next(count)))
    with patch.object(dt, "datetime", Clock), patch.object(uuid, "uuid4", identifier):
        yield


def prepare(b, setup):
    """Exercise real commands, including immutable decisions. Inject only explicitly configured capacity."""
    from service import now, uid
    def add(command, **payload):
        return b.command(command, payload, uid(), b.rev())
    refs = {}
    if "cap" in setup:
        with b.operation("user", "fixtureCapacity", uid()), b.tx():
            b.c.execute("INSERT INTO day_plans(day,capacity_minutes,precision,updated_at) "
                        "VALUES(?,?,'detailed',?)", (day(), setup["cap"], now()))
            b.c.execute("UPDATE app_state SET revision=revision+1 WHERE id=1")
    scene = setup.get("scene")
    pool = [
        ("整理访谈录音", "标记录音里的关键段落", 30, 0),
        ("备份照片", "复制样片到硬盘", 15, 2),
        ("归档", "整理旧底片", 55, 3),
        ("做简报", "了解展览场地", None, 6),
    ]
    tasks = setup.get("items", pool[:{"voice":1, "pool":4, "done":1, "two":2}.get(scene, 0)])
    for n, (title, step, minutes, due) in enumerate(tasks):
        item = add("createItem", title=title, dueAt=day(due) if due is not None else None)["itemId"]
        a = add("decompose", itemId=item, actions=[dict(title=step, minutes=minutes)])["actionIds"][0]
        refs[f"i{n}"] = {"type":"item", "id":item}
        refs[f"a{n}"] = {"type":"action", "id":a}
        if scene == "two" or n in setup.get("planned", []):
            add("schedule", day=day(), actionIds=[a], baseline=n == 0,
                protection="core" if setup.get("core") and n == 0 else "normal")
        if scene == "done":
            add("complete", actionId=a)
    if scene == "methods":
        add("setMethod", scope="调研", key="起步", content="先找一个反例，写下它推翻了哪个假设。")
        add("setMethod", scope="木工", key="起步", content="先测木板厚度再画线。")
        item = add("createItem", title="调研夜间公交需求", methodScope="调研")["itemId"]
        refs["i0"] = {"type":"item","id":item}
    for n,(title,offset,start,end) in enumerate(setup.get("busy",[])):
        i = add("createCalendar",title=title,timezone="Asia/Shanghai",
                startsAt=day(offset)+"T"+start+"+08:00",endsAt=day(offset+int(end<start))+"T"+end+"+08:00")
        refs[f"e{n}"] = {"type":"calendar","id":i["calendarId"]}
    if setup.get("deny"):
        b.set_permissions({**b.permissions(), setup["deny"]:"deny"}, b.rev())
    if setup.get("confirm"):
        b.set_permissions({**b.permissions(), setup["confirm"]:"confirm"}, b.rev())
    return refs


def state(b):
    # Include archived rows. Comparing only the current projection can hide an unauthorized deletion.
    snapshot = {k:b.rows(q + " ORDER BY rowid") for k, q in {
        "items": "SELECT id,title,due_at,method_scope,status,outcome,progress FROM items",
        "actions": "SELECT id,title,estimated_minutes,note,completion_criterion,item_id,status FROM actions",
        "units": "SELECT id,day,status,position,protection,is_baseline FROM plan_units",
        "members": "SELECT unit_id,action_id,active FROM plan_unit_actions",
        "days": "SELECT day,capacity_minutes,baseline_minutes FROM day_plans",
        "directions": "SELECT day,item_id,intended_outcome,status FROM day_directions",
        "events": "SELECT id,title,starts_at,ends_at,timezone,status FROM calendar_events",
        "knowledge": "SELECT id,content,kind,scope,method_key,version,status,valid_until FROM personal_knowledge",
        "uses": "SELECT knowledge_id,version FROM decision_method_uses",
        "waits": "SELECT question,item_id FROM item_waits",
        "execution": "SELECT action_id,kind FROM execution_events",
    }.items()}
    if b.c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mind_calendar_facts'").fetchone():
        from mind_calendar import annotate
        annotate(b.c, snapshot["events"])
    return snapshot


def transport(args, calls):
    from gateway import Model
    from luna import Dialogue, MODEL
    provider = Model("https://synthetic.invalid/v1/chat/completions", MODEL, "test-placeholder")
    dialogue = None if args.dry else Dialogue(args.host, calls)
    provider._request = dialogue.request if dialogue else lambda *a,**kw: {"content":"夹具检查"}
    return provider, dialogue


def run(args, case, fixture):
    from gateway import GatewayBusiness, init_db
    from chat_queue import init_queue, step, submit, history
    from seed_guard import require_empty_seed
    setup = case["setup"]
    with deterministic(case["id"]), tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / "synthetic.sqlite"
        db.write_bytes(fixture)
        require_empty_seed(db)
        init_db(db)
        init_queue(db)
        b = GatewayBusiness(db)
        try:
            refs = prepare(b, setup)
            before = state(b)
            context = {"source":"business", "page":"today"}
            if setup.get("entry"):
                context["entry"] = {"type":setup["entry"],"kind":"period"}
            context.update(setup.get("context", {}))
            chosen = [refs[x] for x in setup.get("refs", [setup["ref"]] if "ref" in setup else [])]
            q = submit(db, {"requestId":case["id"],"text":case["text"],"context":context,"refs":chosen})
            calls = []
            provider, dialogue = transport(args, calls)
            success = step(db, provider)
            if dialogue:
                dialogue.finish()
            message, = history(db)["messages"]
            assert message["jobId"] == q["jobId"]
            after = state(b)
            pending = b.pending_approvals()
            receipt = None
            if pending:
                # Verify applicability on the disposable copy, separately from the pre-confirm state.
                try:
                    b.resolve_approval(q["jobId"], True, b.rev())
                    receipt = state(b)
                except Exception as exc:
                    receipt = {"error":type(exc).__name__}
            assert b.c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
            return {"id":case["id"], "domain":case["domain"], "input":case["text"],
                    "settled":success, "status":message["status"], "reply":message["reply"],
                    "error":message.get("errorCode"), "before":before,"after":after,
                    "pending":pending, "accepted":receipt, "calls":calls, "day":day(),
                    "receipt":message.get("receipt"),"approvedReceipt":(
                        history(db)["messages"][0].get("receipt") if pending else None)}
        finally:
            b.c.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE.parents[1])
    parser.add_argument("--cases", type=Path, default=HERE/"development.json")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry", action="store_true", help="No model. Fixture validation only.")
    mode.add_argument("--luna", action="store_true", help="Real GPT-5.6 Luna medium via an authorized Codex session")
    parser.add_argument("--resume", action="store_true", help="Continue identical interrupted runs")
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root), str(root/"modules")]
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    case_data = args.cases.read_bytes().replace(b"\r\n", b"\n")
    cases = json.loads(case_data)
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
        if set(args.only) != {c["id"] for c in cases}:
            parser.error("unrecognized case id")
    if not cases or len({c["id"] for c in cases}) != len(cases):
        parser.error("case IDs must be nonempty and unique")
    modules = sorted((root/"modules").glob("*.py")) + [root/"server.py"]
    revision = subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    from luna import Codex, MODEL, EFFORT
    meta = {"source":revision, "runtimeHash":hashlib.sha256(b"".join(
        p.name.encode()+b"\0"+p.read_bytes().replace(b"\r\n",b"\n") for p in modules)).hexdigest(),
        "casesHash":hashlib.sha256(case_data).hexdigest(), "model":MODEL, "dry":args.dry,
        "effort":EFFORT,"adapter":hashlib.sha256((HERE/"luna.py").read_bytes().replace(b"\r\n",b"\n")).hexdigest()}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            prev = json.loads(line)
            if prev["meta"] != meta or prev["id"] in done:
                parser.error("runtime, corpus, run settings or row identity mismatch")
            done.add(prev["id"])
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x", encoding="utf-8", newline="\n") as stream:
        args.host = host
        for case in cases:
            if case["id"] in done:
                continue
            t = time.monotonic()
            result = run(args, case, fixture)
            result.update(meta=meta, seconds=round(time.monotonic()-t,3))
            stream.write(json.dumps(result, ensure_ascii=False, separators=(",",":"))+"\n")
            stream.flush()
            print(case["id"], result["status"], result["error"], len(result["calls"]),
                  result["seconds"], (result["reply"] or "")[:75].replace("\n"," "), flush=True)


if __name__ == "__main__":
    main()
