"""Open synthetic v0.10 data from another version, twice. No existing DB argument."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]
from chat_queue import history, init_queue
from gateway import GatewayBusiness, init_db
from mind_controls import save
from service import uid
from tools import db_snapshot, evidence
from tools.evidence import require


def old_state(db):
    """In a fresh interpreter use only the legacy business implementation."""
    from chat_queue import init_queue, step, submit
    from gateway import GatewayBusiness, init_db
    from service import uid

    init_db(db)
    init_queue(db)
    b = GatewayBusiness(db)
    try:
        if b.c.execute("SELECT count(*) FROM ai_jobs").fetchone()[0]:
            raise ValueError("Use the audited empty fixture")
        def command(kind, **payload):
            return b.command(kind, payload, uid(), b.rev())
        day = b.today()
        item = command("createItem", title="核对放映清单")["itemId"]
        act, = command("decompose", itemId=item, actions=[{"title":"核对字幕","minutes":10}])["actionIds"]
        command("schedule", day=day, actionIds=[act], baseline=True)
        command("editAction", actionId=act, minutes=20)
        meeting = command("createCalendar", title="字幕复核", timezone="Asia/Shanghai",
                          startsAt=day+"T14:05:00+08:00", endsAt=day+"T15:00:00+08:00")["calendarId"]
        single = None
        if (Path("modules") / "single_actions.py").is_file():
            single = command("createSingleAction", title="取回样片", minutes=15)["actionId"]
        policy = b.permissions()
        b.set_permissions({**policy, "planning":"deny"}, b.rev())
        proposal = {"commands":[{"type":"setMethod","payload":{
            "scope":"放映","key":"开场","content":"先试听十秒"}}],"reply":"好","reason":"按本次要求"}
        def fake(messages, tools):
            return {"content":None, "tool_calls":[{"id":"demo","type":"function","function":{
                "name":"apply_changes", "arguments":json.dumps(proposal, ensure_ascii=False)}}]}
        job = submit(db, dict(text="请记住，放映前先试听十秒", requestId=uid()))["jobId"]
        if not step(db, fake) or len(b.pending_approvals()) != 1:
            raise ValueError("Expected a pending explicit confirmation")
        return dict(day=day, action=act, item=item, event=meeting, single=single, job=job, revision=b.rev())
    finally:
        b.c.close()


def rows(db):
    # The only database is made here, using the reviewed seed digest.
    with closing(sqlite3.connect(db)) as c:
        db_snapshot.validate(c)
        names = [x[0] for x in c.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'")]
        return {t: sorted(c.execute('SELECT * FROM "' + t.replace('"','""') + '"'), key=repr)
                for t in names}


def reopen(db):
    init_db(db)
    init_queue(db)
    return rows(db)


def run(source, approved):
    import inspect
    old = evidence.identity(source)
    fixture = (source / "weibu-v0.10.sqlite").read_bytes()
    db_snapshot.require_seed_digest(fixture)
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        db = base / "upgrade.sqlite"
        db.write_bytes(fixture)
        code = ("import json, sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path.cwd()/'modules'))\n"
                + inspect.getsource(old_state) + "\nprint(json.dumps(old_state(Path(sys.argv[1]))))")
        test = json.loads(subprocess.check_output([sys.executable, "-B", "-c", code, str(db)], cwd=source))
        before = rows(db)
        after = reopen(db)
        require(all(after.get(k) == v for k, v in before.items()), "Legacy changes on open")
        require(after == reopen(db), "Second open must be idempotent")
        b = GatewayBusiness(db)
        try:
            require(b.rev() == test["revision"] and b.permissions()["planning"] == "deny", "State changed")
            plan, = b.live(test["day"])
            require(plan["is_baseline"] and b.one("actions", test["action"])["estimated_minutes"]==20,
                    "Plan or estimate changed")
            require(not b.methods_for_scope("放映")["methods"], "Memory was applied on open")
            message, = history(db)["messages"]
            require(message["jobId"]==test["job"] and message["approval"], "Lost pending confirmation")
            b.resolve_approval(test["job"], approved, b.rev())
            require(len(b.methods_for_scope("放映")["methods"])==int(approved), "Wrong memory decision")
            require(not b.pending_approvals(), "Confirmation left open")
            if approved:
                require(b.resolve_approval(test["job"], True, b.rev())["duplicate"], "Duplicate approval")
            if test["single"]:
                b.command("editAction", dict(actionId=test["single"], minutes=30), uid(), b.rev())
                action, = [a for a in b.state()["actions"] if a["id"] == test["single"]]
                require(action["standalone"] and b.one("actions",test["single"])["estimated_minutes"]==30,
                        "Standalone action lost after editing")
            b.command("editCalendar", dict(calendarId=test["event"], location="二号厅"), uid(), b.rev())
            event, = b.projection()["schedules"]
            require(event["location"]=="二号厅" and event["start"]=="14:05", "Changed event time")
            setting = dict(kind="day", value=dict(day=test["day"],capacityMinutes=45,floorCount=1),
                           expectedRevision=b.rev(), opId=uid())
            save(b, setting)
            require(save(b, setting)["duplicate"], "Idempotency lost")
        finally:
            b.c.close()
        backup = base / "restored.sqlite"
        db_snapshot.snapshot(db, backup)
        require(rows(db)==reopen(backup), "Recovered database differs")
        return dict(source=old["commit"], approved=approved, oldTables=len(before), newTables=len(after),
                    oldRows=sum(map(len, before.values())), standalone=bool(test["single"]), snapshot=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", action="append", type=Path, required=True, help="Clean, trusted old source tree")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    report = [run(path.resolve(strict=True), choice) for path in args.base for choice in (True, False)]
    print(json.dumps(report, ensure_ascii=False))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
