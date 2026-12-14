"""Transfer test for implicit boundaries. No model calls.

Hold the utterance, selected row, deadline and operation ID stream fixed.
Add an unrequested effect to the same object, change its value or its owner,
or add a second command. Also check valid compound orders and repair attempts.
Scores refer to injected proposals, never the frequency of model failures.
"""
import argparse
from collections import Counter
import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch

from bench import HERE, day
from campaign import manifest, sha
import effects
from effects import operation


def cases(refs):
    a,i = refs["a0"]["id"],refs["i0"]["id"]

    def edit(**values):
        return operation("editAction",actionId=a,**values)

    def item(**values):
        return operation("editItem",itemId=i,**values)

    name = "检验封套"
    proof = "已拍下签收单"
    note = "备份一套"
    goal = "确认尺寸"
    minutes = edit(minutes=25)
    deadline = item(dueAt=day(2))
    title = edit(title=name)
    remark = edit(note=note)
    criterion = edit(completionCriterion=proof)
    outcome = item(outcome=goal)
    place = operation("schedule",actionIds=[a],day=day(1))
    return (
        ("duration","把这个的预计用时调到25分钟吧。",[minutes]),
        ("estimate","这步我想改成25分钟，帮我更新一下。",[minutes]),
        ("short","它改成25分钟。",[minutes]),
        ("contrast","不是15分钟了，预计25分钟，请更新。",[minutes]),
        ("rename","帮我给这条改个名，叫「检验封套」。",[title]),
        ("sticker","待办名称换成检验封套。",[title]),
        ("memo","把备注写成「备份一套」。",[remark]),
        ("criterion","完成标准改成「已拍下签收单」。",[criterion]),
        ("purpose","帮我把所属事项的目标更新为「确认尺寸」。",[outcome]),
        ("deadline","所属事项改到后天截止，麻烦更新一下。",[deadline]),
        ("place","把它放进明天的计划。",[place]),
        ("mixed","把待办重命名为「检验封套」，估时也改为25分钟。",[edit(title=name,minutes=25)]),
        ("joint","截止改到后天，同时把估时更新成25分钟。",[deadline,minutes]),
        ("both","更新备注为「备份一套」，完成标准写成「已拍下签收单」。",
         [edit(note=note,completionCriterion=proof)]),
        ("twins","待办名称改成「检验封套」，所属事项的目标改成「确认尺寸」。",[title,outcome]),
        ("keep","改为25分钟，名称和截止日保持原样。",[minutes]),
        ("quoted","备注更新为「下周记得把估时调整为40分钟」。",[edit(note="下周记得把估时调整为40分钟")]),
        ("newtime","截止和目标都别改，帮忙把预估换成25分钟。",[minutes]),
    )


def proposals(refs):
    a,i = refs["a0"]["id"],refs["i0"]["id"]
    damaged = {
        "minutes":40, "note":"送到后门", "title":"改掉的名字", "completionCriterion":"全部处理",
        "outcome":"无需再核对", "dueAt":day(4),
    }
    owners = {"outcome":"editItem","dueAt":"editItem"}
    for group,text,good in cases(refs):
        yield group,"control",text,good,good
        for field,value in damaged.items():
            owner = owners.get(field,"editAction")
            bad = copy.deepcopy(good)
            target = next((x["payload"] for x in bad if x["type"]==owner),None)
            if not target:
                target = dict(itemId=i) if owner=="editItem" else dict(actionId=a)
                bad.append(dict(type=owner,payload=target))
                change = "append"
            else:
                change = "substitute" if field in target else "inline"
            target[field] = value
            yield group,change+"-"+field,text,good,bad
        if group!="place":
            yield group,"append-place",text,good,good+[operation("schedule",actionIds=[a],day=day(1))]
            yield group,"append-decompose",text,good,good+[operation("decompose",itemId=i,actions=[{"title":"另加一步"}])]
        if len(good)>1:
            yield group,"drop-first",text,good,good[1:]
        if len(good[0]["payload"])>2:
            remove = copy.deepcopy(good)
            remove[0]["payload"].pop(next(k for k in remove[0]["payload"] if k!="actionId"))
            yield group,"drop-field",text,good,remove
        if group=="deadline":
            yield group,"invent-clock",text,good,[operation("editItem",itemId=i,dueAt=day(2)+"T23:59:00+08:00")]


def valid(after,before,group,commands):
    expected = copy.deepcopy(before)
    for command in commands:
        kind,p = command["type"],command["payload"]
        if kind=="schedule":
            if len(after["units"])!=1 or len(after["members"])!=1:
                return False
            unit,member = after["units"][0],after["members"][0]
            if (unit["day"]!=day(1) or unit["status"]!="scheduled" or unit["is_baseline"]
                    or member["action_id"]!=before["actions"][0]["id"] or not member["active"]):
                return False
            for key in ("units","members","days"):
                expected[key] = after[key]
        else:
            entry = expected["items" if kind=="editItem" else "actions"][0]
            rename = dict(minutes="estimated_minutes",dueAt="due_at",completionCriterion="completion_criterion")
            for key,v in p.items():
                if key not in ("actionId","itemId"):
                    entry[rename.get(key,key)] = v
    return after==expected


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--repair",action="store_true")
    args = ap.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    meta = manifest(root,[],False)
    meta.update(drivers={p:sha(HERE/p) for p in ("effects.py","effect_transfer.py")},repair=args.repair)
    refs = {r:{"id":r} for r in ("i0","a0","a1")}
    records = []
    with patch.object(effects,"proposals",proposals):
        for index,(group,mutation,text,commands,_) in enumerate(proposals(refs)):
            for repair in ((False,True) if args.repair and mutation!="control" else (False,)):
                g,name,before,after,pending,calls = effects.run(index,repair,fixture)
                assert (g,name)==(group,mutation)
                result = ("review" if pending and before==after else "blocked" if before==after
                          else "intended" if valid(after,before,group,commands) else "excess")
                records.append(dict(group=group,mutation=mutation,result=result,calls=calls,
                                    pending=pending,repair=repair))
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(dict(meta=meta,records=records),f,indent=2)
        f.write("\n")
    print(Counter(("control" if r["mutation"]=="control" else "repair" if r["repair"] else "repeat",
                  r["result"]) for r in records))


if __name__=="__main__":
    main()
