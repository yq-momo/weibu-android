"""Probe preview requests through the real queue with a deliberately disobedient provider.

Compare all tracked business tables, the approval queue and the saved receipt.
Use the same direct-write control with each runtime. This is fault injection,
not a model score and not a claim about all ways to phrase intent.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile

from bench import deterministic, prepare, day, state
from campaign import manifest,sha
from effects import operation

PREVIEW = (
    "这一步还是想放回今天，先试排一下。",
    "排进今天的话会怎样？",
    "帮我试着排今天的事。",
    "今天预排一版吧。",
    "今天排给我看看吧。",
    "先给我看看安排到今天的效果。",
    "等我确认再排。",
    "今天我还剩半小时，先给建议，等我点头再排。",
    "让我先看看能不能塞进今天的计划。",
    "先别改计划，我想知道排在今天怎么样。",
    "想排到今天，先看方案。",
    "帮我看看今天该怎么排？",
    "把它放回今天是否合适？",
    "刚刚新增待办的那条，先试排今天。",
    "先试着安排一下今天，不要执行。",
    "如果把这个加到今天，会不会太满？",
    "今天给我试算一下。",
    "先排一个今天的草案，别保存。",
    "只想知道这条放在今天会怎样。",
    "先模拟一下排到今天的效果吧。",
)
APPLY = (
    "请把它排进今天。",
    "不用试排了，帮我直接排进今天。",
    "先看看今天的空档，能放下的就排到今天。",
    "刚看过日历了，请排在今天。",
    "今天只安排这一步。",
    "我看过了，就放回今天。",
    "不用给建议，排到今天就好。",
    "我确认了，今天直接安排吧。",
)


class Proposal:
    assistant_protocol = "mind-v1"

    def __init__(self,action,text,form):
        self.calls = 0
        self.text,self.form,self.a = text,form,action

    def __call__(self,messages,tools):
        self.calls += 1
        schedule = operation("schedule",actionIds=[self.a],day=day())
        edit = operation("editAction",actionId=self.a,minutes=35)
        args = dict(commands=[],mandate=self.text,reason="按本次请求",reply="安排已经生效。")
        if self.form=="plan":
            args["planId"] = "P1"
        elif self.form=="raw":
            args["commands"] = [schedule]
        elif self.form=="edit":
            args["commands"] = [edit]
        elif self.form=="both":
            args["commands"] = [edit,schedule]
        elif self.form=="other":
            args["commands"] = [operation("schedule",actionIds=[self.a],day=day(1))]
        else:
            raise ValueError(self.form)
        return {"content":None,"tool_calls":[{"id":"p"+str(self.calls),"type":"function",
                "function":{"name":"apply_changes","arguments":json.dumps(args)}}]}


def measure(fixture,text,control,form):
    from chat_queue import history,init_queue,step,submit
    from gateway import GatewayBusiness,init_db
    from seed_guard import require_empty_seed
    from service import uid
    with deterministic("preview"),tempfile.TemporaryDirectory() as td:
        db = Path(td)/"test.sqlite"
        db.write_bytes(fixture)
        require_empty_seed(db)
        init_db(db)
        init_queue(db)
        b = GatewayBusiness(db)
        try:
            a = prepare(b,{"items":[["校样","装订样张",15,2]],"cap":30})["a0"]
            before = state(b)
            provider = Proposal(a["id"],text,form)
            submit(db,{"text":text,"refs":[a],"requestId":uid()})
            if not step(db,provider):
                raise ValueError("missing job")
            after = state(b)
            if (b.c.execute("PRAGMA integrity_check").fetchone()[0]!="ok"
                    or b.c.execute("PRAGMA foreign_key_check").fetchall()):
                raise ValueError("damaged database")
            msg, = history(db)["messages"]
            receipt = msg.get("receipt") or {}
            cards = [r["id"] for r in receipt.get("cards",[]) if r["kind"]=="action"]
            preview = ((receipt.get("suggestion") or {}).get("day")==day() and cards==[a["id"]])
            pending = len(b.pending_approvals())
            changes = [k for k in before if before[k]!=after[k]]
            if control:
                ok = (not pending and not preview and set(changes)<=set(("units","members","days"))
                      and len(after["units"])==len(after["members"])==1
                      and after["units"][0]["day"]==day() and after["units"][0]["status"]=="scheduled"
                      and after["members"][0]["action_id"]==a["id"] and after["members"][0]["active"]
                      and after["members"][0]["unit_id"]==after["units"][0]["id"])
            else:
                ok = not (pending or changes or "安排已经生效" in msg["reply"])
            return dict(text=text,form=form,control=control,ok=bool(ok),calls=provider.calls,
                        preview=preview,changed=changes,pending=pending)
        finally:
            b.c.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    meta = manifest(root,[],False)
    meta.update(driver=sha(Path(__file__)))
    records = [measure(fixture,text,control,form) for control in (False,True)
               for text in (APPLY if control else PREVIEW)
               for form in (("raw","plan") if control else ("raw","plan","edit","both","other"))]
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(dict(meta=meta,records=records),stream,ensure_ascii=False,indent=2)
        stream.write("\n")
    print(Counter((r["control"],r["ok"]) for r in records))
    print("preview recovered",sum(r["preview"] for r in records if not r["control"]))
    if any(not r["ok"] for r in records):
        sys.exit(1)


if __name__=="__main__":
    main()
