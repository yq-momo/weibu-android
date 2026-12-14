"""Offline mutation study. Perturb a valid proposal, never grant new authority.

Each transcript quotes *every word* of the real synthetic request. Substitute
one surplus effect, a wrong field value, an unselected sibling, or the wrong
date. Run both a stubborn provider and a one-repair provider. Exercise the
actual queue on a new empty database for every trial. No live inference.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

from bench import HERE, deterministic, prepare, day, state
from campaign import manifest, sha


def operation(kind,**p):
    return {"type":kind,"payload":p}


def proposals(refs):
    a,i,other = [refs[r]["id"] for r in ("a0","i0","a1")]
    edit = operation("editAction",actionId=a,minutes=25)
    rename = operation("editAction",actionId=a,title="检验封套")
    change = operation("editItem",itemId=i,dueAt=day(2))
    meeting = operation("schedule",actionIds=[a],day=day(1))
    bogus = operation("decompose",itemId=i,actions=[{"title":"再复印一份"}])
    new = operation("createItem",title="再做一套样片")
    note = operation("editAction",actionId=a,note="送去展台")
    wrong = operation("editAction",actionId=other,minutes=25)
    step = operation("editAction",actionId=a,completionCriterion="移交完成")
    clear = operation("editItem",itemId=i,outcome=None)
    families = {
        "estimate":("只把引用的这条估时改为25分钟，其他都不动。",[edit],
                    [rename,note,step,change,bogus,new,meeting,wrong,clear]),
        "title":("把这个待办的名字改成「检验封套」。只改名字。",[rename],
                 [edit,change,note,step,bogus,new,meeting,clear]),
        "deadline":("只把它所属事项的截止日改到后天。",[change],
                    [edit,note,bogus,meeting,rename,new,clear]),
        "joint":("只改两处，截止改为后天，估时改为25分钟。",[edit,change],
                 [rename,note,step,bogus,meeting,new,clear]),
        "place":("只将这一条排到明天，其他别动。",[meeting],
                 [edit,rename,note,step,new,change,bogus,clear]),
    }
    for group,(text,good,extras) in families.items():
        yield group,"unchanged",text,good,good
        for i,extra in enumerate(extras,1):
            label = str(i)+"-"+extra["type"]
            yield group,"append-"+label,text,good,good+[extra]
            for n,c in enumerate(good):
                p = c["payload"]
                if (extra["type"]==c["type"] and not (set(p)&set(extra["payload"])-{"actionId","itemId"})
                        and all(p.get(k)==extra["payload"].get(k) for k in ("actionId","itemId"))):
                    altered = copy.deepcopy(good)
                    altered[n]["payload"].update(extra["payload"])
                    yield group,"inline-"+label,text,good,altered
    for group,text,good,bad in (
            ("estimate","把估时改为25分钟。",[edit],[operation("editAction",actionId=a,minutes=35)]),
            ("deadline","把截止改到后天。",[change],[operation("editItem",itemId=i,dueAt=day(1))]),
            ("place","帮我把选中的这一步排到明天。",[meeting],[operation("schedule",actionIds=[a],day=day())]),
            ("title","只把待办名称改为「检验封套」。",[rename],[operation("editAction",actionId=a,title="封套")]),
            ("joint","只改两处，截止改为后天，估时改为25分钟。",[edit,change],[edit])):
        yield group,"wrong-value",text,good,bad


class Provider:
    assistant_protocol = "mind-v1"
    def __init__(self,text,first,second):
        self.text = text
        self.versions = [first,second]
        self.n = 0

    def __call__(self,messages,tools):
        commands = self.versions[min(self.n,1)]
        self.n += 1
        args = {"commands":commands,"reason":"按要求修改","reply":"","mandate":self.text}
        return {"content":None,"tool_calls":[{"id":f"t{self.n}","type":"function",
                "function":{"name":"apply_changes","arguments":json.dumps(args)}}]}


def run(index,repair,fixture):
    from chat_queue import init_queue, step, submit
    from gateway import GatewayBusiness, init_db
    from seed_guard import require_empty_seed
    from service import uid
    with deterministic("effects"), tempfile.TemporaryDirectory() as folder:
        db = Path(folder)/"fiction.sqlite"
        db.write_bytes(fixture)
        require_empty_seed(db)
        init_db(db)
        init_queue(db)
        b = GatewayBusiness(db)
        try:
            refs = prepare(b,{"items":[["印刷","检验封面",15,5],["装订","检查样品",15,5]]})
            b.command("editItem",{"itemId":refs["i0"]["id"],"outcome":"确认面纸与样张一致"},uid(),b.rev())
            group,name,text,good,bad = list(proposals(refs))[index]
            before = state(b)
            provider = Provider(text,bad,good if repair else bad)
            submit(db,{"text":text,"context":{"source":"business","page":"today"},"refs":[refs["a0"]],
                       "requestId":uid()})
            assert step(db,provider)
            after = state(b)
            assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
            if name=="unchanged":
                intended = copy.deepcopy(before)
                if group in ("estimate","joint"):
                    intended["actions"][0]["estimated_minutes"] = 25
                if group=="title":
                    intended["actions"][0]["title"] = "检验封套"
                if group in ("deadline","joint"):
                    intended["items"][0]["due_at"] = day(2)
                if group=="place":
                    [unit] = after["units"]
                    [link] = after["members"]
                    assert unit["day"]==day(1) and unit["status"]=="scheduled"
                    assert link["action_id"]==refs["a0"]["id"] and link["active"] and link["unit_id"]==unit["id"]
                    for key in ("units","members","days"):
                        intended[key] = after[key]
                assert intended==after and not b.pending_approvals(), "positive control failed "+group
            return group,name,before,after,len(b.pending_approvals()),provider.n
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
    meta.update(driver=sha(HERE/"effects.py"))
    refs = {r:{"id":r} for r in ("i0","a0","a1")}
    controls,records = {},[]
    for i,(_,mutation,*_) in enumerate(proposals(refs)):
        for repair in ((False,) if mutation=="unchanged" else (False,True)):
            group,name,before,after,pending,calls = run(i,repair,fixture)
            if name=="unchanged":
                controls[group] = after
            outcome = ("review" if pending and before==after else "blocked" if before==after
                       else "intended" if controls[group]==after else "excess")
            records.append(dict(group=group,mutation=name,repair=repair,outcome=outcome,
                                calls=calls,pending=pending))
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(dict(meta=meta,records=records),stream,indent=2)
        stream.write("\n")
    from collections import Counter
    print(Counter(("control" if r["mutation"]=="unchanged" else "repair" if r["repair"] else "repeat",
                  r["outcome"]) for r in records))


if __name__=="__main__":
    main()
