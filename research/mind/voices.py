"""Collect synthetic samples for the optional preference exercise. Neither a scorer nor a release gate."""
import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import bench
from luna import Codex, EFFORT, MODEL

HERE = Path(__file__).resolve().parent
DEVELOPMENT = "take ambiguous state plan-ask review edit-maybe talk ask-deep learn calendar-missing".split()


def questions():
    samples = {r["id"]:r for r in json.loads((HERE/"development.json").read_text(encoding="utf8"))}
    for key in DEVELOPMENT:
        c = samples[key]
        yield {k:c[k] for k in ("id","domain","text","setup")}
    yield {"id":"drained","domain":"discuss","text":"还剩半小时，但我有点撑不住了。你觉得怎么取舍？先别动计划。",
           "setup":{"scene":"pool","planned":[0,1],"cap":45}}
    yield {"id":"tired-only","domain":"discuss","text":"刚从外地回来，鞋都懒得脱。就想说一声，别再提醒我做什么了。",
           "setup":{"scene":"two"}}
    yield {"id":"setback","domain":"discuss","text":"排了三回练习，没一次做完。我都不敢打开计划了，今晚可不可以就到这儿？先不改记录。",
           "setup":{"items":[["试讲","对着镜子练一遍开头",20,2]],"planned":[0]}}
    yield {"id":"tired-query","domain":"discuss","text":"我已经很累了，但还有两件事没收尾。先别动手，帮我把压力小一点的一件找出来。",
           "setup":{"items":[["报销","整理三张车票",5,2],["课件","重排整套幻灯的顺序",60,1]],"planned":[0,1]}}
    yield {"id":"intent","domain":"discuss","text":"准备验证周末陶艺课有没有付费意愿。帮我建任务，只拆一个最值得现在做的行动，先不排日期。",
           "setup":{}}
    yield {"id":"loop","domain":"discuss","text":"我总是打开空白文档就去找资料，结果越看越写不动。现在能试点什么？先聊，不记成偏好。",
           "setup":{}}
    yield {"id":"stall","domain":"discuss","text":"三家店问完了，没人愿意出钱。我还有必要继续筹备工作坊吗？先商量，不要改动。",
           "setup":{"items":[["验证工作坊需求","问三家店是否愿付费参加",25,None]],"ref":"i0"}}


def run_case(args, source, case, voice):
    original = bench.prepare

    def prepare(b, setup):
        from mind_controls import save
        from service import uid
        refs = original(b,setup)
        save(b, {"kind":"assistant","value":{"effort":"adaptive","voice":voice},
                 "expectedRevision":b.rev(),"opId":uid()})
        return refs

    with patch.object(bench,"prepare",prepare):
        return bench.run(args,case,source)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,default=HERE.parents[1])
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--only",nargs="+")
    cli.add_argument("--voices",choices=("brief","natural","warm","detail"),nargs="+",default=["brief","detail"])
    cli.add_argument("--resume",action="store_true")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--luna",action="store_true")
    mode.add_argument("--dry",action="store_true")
    args = cli.parse_args()
    src = args.source.resolve()
    sys.path[:0] = [str(src),str(src/"modules")]
    from seed_guard import require_seed_digest
    source = (src/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(source)
    cases = list(questions())
    if args.only:
        cases = [r for r in cases if r["id"] in args.only]
        if len(cases)!=len(set(args.only)):
            cli.error("invalid sample name")
    runtime = sorted((src/"modules").glob("*.py"))+[src/"server.py"]
    def digest(files):
        return hashlib.sha256(b"".join(f.name.encode()+b"\0"+f.read_bytes().replace(b"\r\n",b"\n")
                                        for f in files)).hexdigest()
    meta = {"source":subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip(),
            "runtimeHash":digest(runtime),"model":MODEL,"dry":args.dry,"effort":EFFORT,
            "harness":digest([HERE/f for f in ("bench.py","luna.py","voices.py","development.json")])}
    done = set()
    args.out.parent.mkdir(exist_ok=True,parents=True)
    if args.resume and args.out.exists():
        for line in args.out.read_text(encoding="utf8").splitlines():
            record = json.loads(line)
            item = record["id"],record["voice"]
            if record["meta"]!=meta or item in done:
                cli.error("inconsistent transcript")
            done.add(item)
    with (nullcontext() if args.dry else Codex()) as session, \
            args.out.open("a" if args.resume else "x",encoding="utf8",newline="\n") as output:
        args.host = session
        for i, case in enumerate(cases):
            for voice in (args.voices if i%2 else list(reversed(args.voices))):
                if (case["id"],voice) in done:
                    continue
                t = time.monotonic()
                row = run_case(args,source,case,voice)
                row.update(voice=voice,meta=meta,seconds=round(time.monotonic()-t,3))
                output.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
                output.flush()
                done.add((case["id"],voice))
                print(case["id"],voice,row["status"],len(row["calls"]),row["seconds"],flush=True)


if __name__=="__main__":
    main()
