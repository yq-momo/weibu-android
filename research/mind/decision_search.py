"""A real proposal comparison experiment. No hook below is imported by the app.

On one *identical* capture try the shipping method, a stronger decomposition
guide, or the guide plus two structured proposals and a local selector. Save
both actions for a later, masked first-vs-selected ablation. All changes,
including the selected proposal, go back through the actual app writer.
"""
import argparse
import contextlib
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

from bench import HERE, run
from campaign import manifest, sha
from luna import Codex

ARMS = ("direct","guide","rank")
ORDER = ((0,1,2),(1,2,0),(2,0,1),(0,2,1),(2,1,0),(1,0,2))
GUIDE = """
下一步只服务于最近一次决定。用户已指定动作或停止点，就精确保留，不能升级难度。
需要你决定时，想想即使猜错也会得到相同结果吗？选能区分两种可能、今天动得了、代价小的一步。
检验别人会不会做，给具体选择，让对方用一次小行动表示，例如让感兴趣的跑友认领一段带队路线，
保留未回和未选择，不只问感不感兴趣。验证购买用真实选择，不把口头回答当成交，不擅定价格。
判断能否用，在眼前材料上做一次可逆的小测试。路被堵住，若能换就查替代路径，明确不能换才查解锁条件。
卡片必须写出具体对象和验证动作。收尾是用户可完成的动作和观察记录，不依赖别人一定答应，不擅自代为联络。"""
RANK = """
用 record_task 提交。本轮一个待办。已指定动作按 fixed 只填一个方案；
需要判断先做什么时填两个不同的小方案。程序会根据证据和可行性只选一个写入，不要说明内部比较。"""

# Partial order is deliberately short. All feature labels come from the model.
# They can rank alternatives; none of them can grant write authority.
SIGNALS = {
    "behaviour":("choice","trial","fact","opinion","preparation"),
    "feasibility":("trial","fact","choice","opinion","preparation"),
    "obstacle":("fact","trial","choice","preparation","opinion"),
    "fixed":("preparation","choice","fact","trial","opinion"),
}


def modified(tool):
    result = deepcopy(tool)
    schema = result["function"]["parameters"]
    fields = schema["properties"]
    def enum(label,names):
        return {"description":label,"type":"string","enum":list(names)}
    option = {"step":fields.pop("step"),"doneWhen":fields.pop("doneWhen"),
              "signal":enum("choice 至少给一个具体对象让对方选择或承诺，泛问是否愿意属 opinion。"
                            "trial 实物或真实试做。fact 查到可核实的条件。preparation 准备。",SIGNALS["fixed"]),
              "access":enum("本人能开始、依赖已知不可用条件、或违反本次限制。",["ready","blocked","conflict"]),
              "finish":enum("能以自己的操作和当前结果收尾，或必须等别人。",["self","other"])}
    fields["aim"] = enum("fixed 用户已给动作。behaviour 行为验证。feasibility 可行性。obstacle 已受阻。",SIGNALS)
    fields["options"] = {"type":"array","minItems":1,"maxItems":2,"items":{"type":"object",
                         "properties":option,"required":list(option),"additionalProperties":False}}
    fields.pop("reply")
    schema["required"] = ["mandate","title","aim","options","reason"]
    return result


def select(raw):
    args = dict(raw)
    options = args.pop("options")
    aim = args.pop("aim")
    if aim not in SIGNALS or not isinstance(options,list) or len(options)!=(1 if aim=="fixed" else 2):
        raise ValueError("invalid alternatives")
    for o in options:
        if (not isinstance(o,dict) or set(o)!={"step","doneWhen","signal","finish","access"}
                or o["signal"] not in SIGNALS[aim] or o["finish"] not in ("self","other")
                or o["access"] not in ("ready","blocked","conflict") or
                not all(isinstance(o[k],str) and o[k].strip() for k in ("step","doneWhen"))):
            raise ValueError("invalid alternative")
    valid = [i for i,o in enumerate(options) if o["access"]=="ready"]
    if not valid:
        raise ValueError("no feasible alternative")

    def cost(i):
        o = options[i]
        return SIGNALS[aim].index(o["signal"]), o["finish"]!="self", i
    chosen = min(valid,key=cost)
    o = options[chosen]
    return dict(args,step=o["step"],doneWhen=o["doneWhen"]),chosen


def schedule(repeats):
    for n in range(repeats):
        for i,case in enumerate(json.loads((HERE/"decisions.json").read_text(encoding="utf-8"))):
            seq = ORDER[i%len(ORDER)]
            for j in reversed(seq) if n%2 else seq:
                yield n+1,case,ARMS[j]


def test_case(case,arm,args,fixture):
    from mind_dialog import Workbench
    import mind_intake
    init,normal = Workbench.start,mind_intake.expand
    feature = {}

    def start(desk,*a,**kw):
        messages,tools = init(desk,*a,**kw)
        feature["capture"] = desk.capture
        if desk.capture and arm!="direct":
            # All arms inherit the same earlier demonstrations.
            messages[0]["content"] += GUIDE
            if arm=="rank":
                messages[0]["content"] += RANK
                tools = [modified(t) if t["function"]["name"]=="record_task" else t for t in tools]
        binary = json.dumps([messages,tools],ensure_ascii=False,separators=(",",":")).encode()
        feature["hash"] = hashlib.sha256(binary).hexdigest()
        return messages,tools

    def expand(raw,desk):
        if arm=="rank" and desk.capture:
            clean,index = select(raw)
            feature.update(aim=raw["aim"],options=raw["options"],chosen=index)
            return normal(clean,desk)
        return normal(raw,desk)
    with patch.object(Workbench,"start",start),patch.object(mind_intake,"expand",expand):
        t = time.monotonic()
        row = run(args,case,fixture)
        row.update(seconds=round(time.monotonic()-t,3),features=feature)
    if not feature:
        raise ValueError("no stimulus recorded")
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--resume",action="store_true")
    p.add_argument("--repeats",type=int,choices=(1,2,3,4),default=2)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--luna",action="store_true")
    args = p.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    config = manifest(root,["decisions"],args.luna)
    meta = dict(config,driver=sha(Path(__file__)),repeats=args.repeats)
    trials = list(schedule(args.repeats))
    offset = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            old = json.loads(line)
            n,case,arm = trials[offset]
            if (old["meta"]!=meta or old["id"]!=case["id"] or old["arm"]!=arm
                    or old["trial"]!=n or old["input"]!=case["text"]):
                p.error("changed protocol")
            offset += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for n,case,arm in trials[offset:]:
            row = test_case(case,arm,args,fixture)
            row.update(meta=meta,arm=arm,trial=n)
            print(n,row["id"],arm,int(row["features"]["capture"]),len(row["calls"]),row["status"],flush=True)
            stream.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()
    if manifest(root,["decisions"],args.luna)!=config:
        raise ValueError("changed runtime")


if __name__=="__main__":
    main()
