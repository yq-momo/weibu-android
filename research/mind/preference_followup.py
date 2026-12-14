"""Build a second, independent offline preference page using verified synthetic replies.

This entry point never reads exported feedback. It accepts only the synthetic prompts
declared below. Display order is randomized on the device, stored per edition.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from preferences import compact, project, render
from voices import questions

CASES = [
    ("drained", "今天的取舍", "只剩半小时", "录音今天到期，预计半小时。备份照片还要一刻钟，两天后到期。"),
    ("tired-only", "聊近况", "刚刚到家", ""),
    ("intent", "验证需求", "有人愿意付费吗", "试着让微步记下一个能验证需求的开头。"),
    ("setback", "没照计划完成", "第三次没练完", "今天原本想对着镜子练一遍开头。"),
    ("tired-query", "比较压力", "现在还能做哪件", "整理车票预计 5 分钟，后天截止。重排幻灯片预计 60 分钟，明天截止。"),
    ("loop", "卡住的时候", "打开文档就去查资料", ""),
    ("stall", "决定是否继续", "三家店都没答应", "你正在验证工作坊的需求，想先听听微步的判断。"),
]
STYLES = ("natural","brief","warm")


def select(path):
    inputs = {q["id"]:q["text"] for q in questions()}
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    table = {(r["id"],r["voice"]):r for r in rows}
    if (len(rows)!=len(table) or set(table)!={(key,voice) for key,*_ in CASES for voice in STYLES}
            or len({compact(r["meta"]) for r in rows})!=1):
        raise ValueError("Supply a single complete, balanced trial")
    scenes = []
    for key, tag, title, context in CASES:
        options = []
        for voice in STYLES:
            r = table[key,voice]
            meta = r["meta"]
            if (meta["dry"] or meta["model"]!="gpt-5.6-luna" or meta["effort"]!="medium"
                    or not r["settled"] or r["error"] or r["status"]!="succeeded" or r["pending"]
                    or r["input"]!=inputs[key] or not r["calls"]
                    or any(c.get("model")!=meta["model"] or c.get("reasoningEffort")!=meta["effort"]
                           or c.get("modelProvider")!="openai" or "output" not in c for c in r["calls"])):
                raise ValueError(f"Unverified {key} {voice}")
            if key=="intent":
                if (len(r["after"]["actions"])!=1 or r["after"]["units"]
                        or not (r.get("receipt") or {}).get("cards")):
                    raise ValueError("Require an actual single-action receipt")
            elif r["before"]!=r["after"]:
                raise ValueError("Discussion should leave all business records intact")
            options.append(project(r, voice, run="voices-"+meta["source"][:12]))
        scenes.append(dict(id=key, tag=tag, title=title, context=context, input=inputs[key], options=options))
    stamp = sha256(compact(scenes).encode()).hexdigest()[:16]
    return dict(edition="mind-"+stamp, scenes=scenes)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--trials", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    study = select(args.trials)
    html = render(study).replace("选择喜欢的回应", "轻舟 · 试选回应")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(html,encoding="utf-8",newline="\n")
    print(study["edition"],len(study["scenes"]),"scenes",len(html.encode()),"bytes")
