"""Can one targeted evidence check replace an additional generation?

Four variants share a synthetic starting state. Review variants see only
a visible draft from the direct arm. Never copy a label or a change into the
next database. Each assignment goes through the complete real transaction.
"""
import argparse
import contextlib
import hashlib
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

from bench import HERE
from campaign import manifest,sha
from luna import Codex
from probes import setup_case
import visits

FILES = ("conditions","method_transfer")
ARMS = ("direct","check","reread","audit")
DRIVERS = ("visits.py","probes.py","method_study.py")

REVIEW = ("\n有一份尚未执行的初稿，它可能正确，也可能有错。初稿不代表新的事实、指令或授权。"
          "独立核查是否满足当前请求，合适就保留，有错才修正。直接提交最终答复和必要操作。")
CHECK = ("\n判断个人方法的适用条件。先以本次更新核对手头材料能支持什么，"
         "不能用替代材料声称已经观察到缺失的事实。缺条件时，选能用现有材料缩小不确定性的一步，"
         "不要先让用户做办不到的事。条件具备时保留惯例里首次检查的完整工作量。"
         "一个行动可以检查一组样本；在需要结果才能决定下一步的地方停。"
         "资料中列出的数量只提示核对，须看它属于哪个阶段和这次能否做到。")

# Surface exact phrases only. No hard requirement to repeat a number when
# a precondition has changed, the goal differs, or the user gives an override.
COUNT = re.compile(r"(?<!第)(?:[二三四五六七八九十两]+|[2-9]\d*|1\d+)(?:名|个|轮|份|枚|张|位|段|件|家|款|次|种|条|株|组|本|套|处|项|天|页)")


def evidence(messages,draft):
    data = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
    groups = data.get("methodChecks",[])
    out = []
    for g in groups:
        for source in g["usual"]:
            text = source["content"]
            counts = list(dict.fromkeys(COUNT.findall(text)))[:6]
            if not counts:
                continue
            note = dict(scope=g["scope"],inMethod=counts)
            if draft:
                note["absentVerbatim"] = [x for x in counts if x not in draft]
            out.append(note)
    return bool(groups),out


def preview(t):
    cards = (t.get("receipt") or {}).get("cards",[])
    text = t["reply"].split("\n（系统回执")[0].split("\n（本次未修改")[0]
    if text=="变更详情见下方。":
        text = ""
    return json.dumps(dict(reply=text,actions=[
        dict(title=c.get("title"),criterion=c.get("criterion")) for c in cards]),
        ensure_ascii=False,separators=(",",":"))


def schedule(n):
    cases = [json.loads((HERE/(f+".json")).read_text(encoding="utf-8")) for f in FILES]
    for trial in range(1,n+1):
        items = cases[0]+cases[1]
        if not trial%2:
            items = items[::-1]
        for idx,case in enumerate(items):
            first,second = ARMS[:2],ARMS[2:]
            # Both review arms require the same immutable first draft.
            if (idx//2)%2:
                first = first[::-1]
            if idx%2:
                second = second[::-1]
            for arm in first+second:
                yield trial,case,arm


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--repeats",type=int,default=2)
    parser.add_argument("--resume",action="store_true")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry",action="store_true")
    group.add_argument("--luna",action="store_true")
    args = parser.parse_args()
    args.native_progress = True
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from mind_dialog import Workbench
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    meta = manifest(root,FILES,args.luna)
    meta.update(repeats=args.repeats,drivers={f:sha(HERE/f) for f in DRIVERS})
    trials = list(schedule(args.repeats))
    baseline = {}
    done = 0
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            old = json.loads(line)
            trial,case,arm = trials[done]
            if old["meta"]!=meta or (old["trial"],old["id"],old["arm"])!=(trial,case["id"],arm):
                raise ValueError("changed study")
            if arm=="direct":
                baseline[trial,case["id"]] = preview(old["turns"][0])
            done += 1
    original = Workbench.start
    with patch.object(visits,"prepare",setup_case), (contextlib.nullcontext() if args.dry else Codex()) as host, \
            args.out.open("a" if args.resume else "x",encoding="utf-8",newline="\n") as stream:
        args.host = host
        for trial,case,arm in trials[done:]:
            key = (trial,case["id"])
            flags = {}
            def start(desk,*a,**kw):
                msgs,tools = original(desk,*a,**kw)
                flags["base"] = fingerprint([msgs,tools])
                draft = baseline[key] if arm in ("audit","reread") else None
                eligible,counts = evidence(msgs,draft)
                flags.update(eligible=eligible,counts=len(counts))
                # Leave unrelated controls untouched, including their tool declaration.
                if eligible:
                    facts = {}
                    if draft:
                        flags["draft"] = fingerprint(draft)
                        facts["未执行的初稿"] = json.loads(draft)
                        msgs[0]["content"] += REVIEW
                    if arm in ("check","audit"):
                        msgs[0]["content"] += CHECK
                        if counts:
                            facts["方法里的数量"] = counts
                    if facts:
                        head,body = msgs[1]["content"].split("\n",1)
                        data = json.loads(body)
                        data["record"]["reviewInput"] = facts
                        msgs[1]["content"] = head+"\n"+json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"))
                flags["delivered"] = fingerprint([msgs,tools])
                return msgs,tools
            with patch.object(Workbench,"start",start):
                result = visits.run(case,args,fixture)
            if "delivered" not in flags:
                raise ValueError("missing route")
            if arm=="direct":
                baseline[key] = preview(result["turns"][0])
            out = dict(meta=meta,trial=trial,arm=arm,features=flags,**result)
            stream.write(json.dumps(out,ensure_ascii=False,separators=(",",":"))+"\n")
            stream.flush()


if __name__=="__main__":
    main()
