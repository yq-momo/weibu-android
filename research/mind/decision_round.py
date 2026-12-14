"""Test a decision demonstration, one labelled plan and a pair of labelled plans.

Single GPT turn per attempted tool submission. Every arm uses the same
permissions, grounding and final writer. The user can get only one step.
The extra fields are proposed properties of the public task, not permissions.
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

import bench
from bench import HERE
from campaign import manifest,sha
from luna import Codex


ARMS = ("plain","guide","label","rank")
ORDER = ((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))
FILES = ("decisions","decision_transfer")
GUIDE = """
只给一条实际行动。先分清用户定了行动，还是只给了目标。
定了行动或收尾点就照做。说发完就行，发出即停，别加等待或收集。
需要你选时，行动要让用户得到能改变下一步的证据。具体写出让谁、拿什么、做哪一下、能看见什么变化。
· 别人是否真会做：给一次小而真实的选择。例，想办厨艺分享会，问愿不愿参加只能听到表态。
  可让几位邻居各报一道能带来的菜，记下菜名、未选或尚未回复。写出让对方具体交出或认领什么。
  花钱要给按实际售价购买或预订的机会，不拿称赞或“愿意买”当下单，不编金额。
· 判断能否用：在手边的材料上做一次小试，对照真实要求，记下差别和可用结论。
· 条件已堵死：保留硬限制，先验证另一条可行的路。只有明确不能换才去核实解锁条件。
行动应能按自己的操作和当下结果收尾，没得到好结果也能勾选。不能要求对方一定答应。"""
LABEL = """
对 record_task 的行动标注能收到的信号、开始条件、停止条件。分类如实填写。
给出能做的方案。用户指定了具体动作就用 exact；让你自己选一个开头不属于指定动作。"""
PAIR = """
record_task 最终只建一条。用户已指定动作时只给这条，不附带备选。
需要你选时，除主方案外在 alternative 放一个不同途径的备选。程序会只提交其中一个。"""


def tool(source,pair):
    obj = deepcopy(source)
    p = obj["function"]["parameters"]
    fields = p["properties"]
    def tag(description,*values):
        return {"type":"string","enum":list(values),"description":description}
    extra = {
        "signal":tag("exact 具体动作由用户指定。commit 选定一个具体对象或实际承诺。test 实际试做或实测判断。"
                     "fact 核实关键条件。opinion 仅问是否愿意。prep 准备材料。",
                     "exact","commit","test","fact","opinion","prep"),
        "access":tag("可动手、缺少必要资源、或违反用户限制。","ready","blocked","outside"),
        "stop":tag("自己的操作和当前结果即可收尾、需等回复、或需要成功的结果。","own","reply","success"),
    }
    fields.update(extra)
    p["required"] += list(extra)
    if pair:
        fields["alternative"] = {"type":"object","description":"只作比较，不额外写入。未指定具体动作时提供。",
            "properties":{k:fields[k] for k in ("step","doneWhen",*extra)},
            "required":["step","doneWhen",*extra],"additionalProperties":False}
    return obj


def choose(raw,pair):
    payload = dict(raw)
    if "alternative" in payload and not pair:
        raise ValueError("invalid fields")
    secondary = payload.pop("alternative",None)
    keys = ("step","doneWhen","signal","access","stop")
    primary = {k:payload.pop(k,None) for k in keys}

    def valid(candidate):
        return (isinstance(candidate,dict) and set(candidate)==set(keys)
                and all(isinstance(candidate[k],str) and candidate[k].strip() for k in keys)
                and candidate["access"] in ("ready","blocked","outside")
                and candidate["signal"] in ("exact","commit","test","fact","opinion","prep")
                and candidate["stop"] in ("own","reply","success"))
    if not valid(primary):
        raise ValueError("invalid fields")
    # Optional proposals cannot displace an explicit user step, add a new
    # command or change a date. A missing backup does not erase a good primary.
    options = [primary]
    if (primary["signal"]!="exact" and valid(secondary) and secondary["signal"]!="exact"
            and secondary["step"]!=primary["step"]):
        options.append(secondary)
    def cost(i):
        c = options[i]
        return (c["signal"] in ("opinion","prep"), c["stop"]=="success",
                c["stop"]=="reply", c["signal"]=="prep", i)
    feasible = [i for i,z in enumerate(options) if z["access"]=="ready"]
    if not feasible:
        raise ValueError("invalid fields")
    ix = min(feasible,key=cost)
    if ix:
        payload.pop("reply",None)
    return dict(payload,step=options[ix]["step"],doneWhen=options[ix]["doneWhen"]),options,ix


def cases():
    return [dict(c,transfer=i>0) for i,name in enumerate(FILES)
            for c in json.loads((HERE/(name+".json")).read_text(encoding="utf-8"))]


def schedule(repeats):
    for r in range(repeats):
        for i,c in enumerate(cases()):
            order = ORDER[i%4]
            for j in (reversed(order) if r%2 else order):
                yield r+1,c,ARMS[j]


def trial(args,c,arm,fixture):
    import mind_intake
    from mind_dialog import Workbench
    prior,convert = Workbench.start,mind_intake.expand
    labelled = arm in ("label","rank")
    pair = arm=="rank"
    f = {}

    def start(desk,*a,**kw):
        messages,tools = prior(desk,*a,**kw)
        f["capture"] = desk.capture
        if desk.capture and arm!="plain":
            text = messages[0]["content"].replace(mind_intake.EXAMPLES,"")
            messages[0]["content"] = text+GUIDE+(LABEL if labelled else "")+(PAIR if pair else "")
            if labelled:
                tools = [tool(t,pair) if t["function"]["name"]=="record_task" else t for t in tools]
        f["hash"] = hashlib.sha256(json.dumps([messages,tools],ensure_ascii=False,
                                               separators=(",",":")).encode()).hexdigest()
        return messages,tools

    def expand(raw,desk):
        if not labelled or not desk.capture:
            return convert(raw,desk)
        clean,options,chosen = choose(raw,pair)
        f.update(options=options,chosen=chosen)
        return convert(clean,desk)

    with patch.object(Workbench,"start",start),patch.object(mind_intake,"expand",expand):
        before = time.monotonic()
        result = bench.run(args,c,fixture)
        result.update(features=f,seconds=round(time.monotonic()-before,3))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--repeats",type=int,choices=(1,2,3,4),default=2)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry",action="store_true")
    mode.add_argument("--luna",action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    sys.path[:0] = [str(source),str(source/"modules")]
    from seed_guard import require_seed_digest
    fixture = (source/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    m = manifest(source,FILES,args.luna)
    meta = dict(m,driver=sha(Path(__file__)),repeats=args.repeats)
    order = list(schedule(args.repeats))
    offset = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            old = json.loads(line)
            n,c,arm = order[offset]
            if (old["meta"]!=meta or old["trial"]!=n or old["id"]!=c["id"] or
                    old["arm"]!=arm or old["input"]!=c["text"]):
                parser.error("test corpus, runtime or order changed")
            offset += 1
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for n,c,arm in order[offset:]:
            r = trial(args,c,arm,fixture)
            r.update(meta=meta,trial=n,arm=arm)
            stream.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()
            print(n,r["id"],arm,r["status"],flush=True)
    if manifest(source,FILES,args.luna)!=m:
        raise ValueError("source of trials changed")


if __name__=="__main__":
    main()
