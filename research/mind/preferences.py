"""Render a single, offline preference exercise from actual synthetic trials.

No network, no user data and no live model. --trials optionally rebuilds the
pinned samples from synthetic JSONL. The Android view reads the same catalogue.
"""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT/"frontend"
CATALOG = UI/"views/preference-cases.js"
HEADER = "const preferenceStudy = "
# Stable names in feedback, not a ranking. Choose pairs before random display order.
PAIRS = [
    ("take","随手记录","取回一把伞","","main","natural"),
    ("ambiguous","纠正安排","把哪个改到明天","今天排了标记录音和备份照片两件事。","brief","natural","main"),
    ("state","当下状态","今天有点累","","main","brief","natural"),
    ("plan-ask","先商量","今天留了 45 分钟","标记录音今天截止，备份照片后天截止。","brief","six"),
    ("calendar-missing","现实日程","还没定好时间","","brief","detail"),
    ("edit-maybe","调整难度","只给自己十分钟","你选中了“标记录音里的关键段落”，原计划用时 30 分钟。","brief","natural"),
    ("ask-deep","不确定的目标","先看看有没有人来","","natural","send"),
    ("cross-ask","有空的一段时间","早上有两段空档","明天 9:15 到 9:40 已排了报备。寄出样带要 15 分钟，导出分镜要连续 35 分钟。","prose","spans"),
    ("learn","个人方法","按我的习惯来","你正在调研夜间公交需求，曾确认先找反例，写下它推翻的假设。","main","detail"),
    ("drained","临时减量","只剩半小时","今天已排了 30 分钟标记录音和 15 分钟备份。录音今天截止，备份还有两天。","rest","natural"),
    ("review","回看进展","这两天做了什么","","main","natural"),
]
RUNS = {"main":"luna-main","six":"luna-dev-06","brief":"voices-08","natural":"voices-08","detail":"voices-08",
        "send":"voices-10","rest":"voices-10","prose":"time-main","spans":"time-17"}
ALIASES = {"send":"natural","rest":"brief"}


def compact(x):
    return json.dumps(x,ensure_ascii=False,separators=(",",":"))


def project(row, tag, run=None):
    rec = row.get("receipt") or {}
    reply = re.sub(r"\n（(?:系统回执：)?本次未修改业务数据。）$","",row["reply"]).strip()
    if rec.get("cards") and reply=="变更详情见下方。":
        reply = ""
    sample = {"id":row["id"]+"."+tag, "run":run or RUNS[tag],"voice":row.get("voice","default"),
              "reply":reply}
    if rec.get("choices"):
        sample["choices"] = rec["choices"]
    cards = []
    for i,c in enumerate(rec.get("cards",[])):
        if c.get("kind")!="action":
            raise ValueError("support this record type before showing it")
        label = "已保存"
        if rec.get("suggestion"):
            label = "试排 · "+("保底" if i<rec["suggestion"]["baseline"] else "进阶")
        elif rec.get("view"):
            label = "原安排"
        if c.get("minutes") is not None:
            label += f" · {c['minutes']} 分钟"
        if c.get("exampleTime"):
            label += " · "+c["exampleTime"]
        entry = {"title":c["title"],"detail":label}
        if c.get("criterion"):
            entry["criterion"] = c["criterion"]
        cards.append(entry)
    if info := rec.get("review"):
        cards.append({"detail":"记录核对",
                      "title":f"勾选 {info['checks']} 次 · 撤销 {info['undos']} 次 · 仍有效 {info['kept']} 次"})
    if cards:
        sample["cards"] = cards
    if not (cards or reply):
        raise ValueError("empty reply")
    return sample


def select(trials):
    logs = {key:[json.loads(line) for line in (trials/(key+".jsonl")).read_text(encoding="utf8").splitlines()]
            for key in set(RUNS.values())}
    scenes = []
    for code,tag,title,context,*versions in PAIRS:
        options = []
        inputs = set()
        for v in versions:
            row, = [r for r in logs[RUNS[v]] if r["id"]==code and r.get("voice",v)==ALIASES.get(v,v)]
            meta = row["meta"]
            if (meta["dry"] or meta["model"]!="gpt-5.6-luna" or meta["effort"]!="medium"
                    or not row["settled"] or row["error"] or row["status"]!="succeeded" or not row["calls"]):
                raise ValueError(f"unverified sample {code} {v}")
            inputs.add(row["input"])
            options.append(project(row,v))
        prompt, = inputs
        scenes.append(dict(id=code,title=title,tag=tag,context=context,input=prompt,options=options))
    stamp = sha256(compact(scenes).encode()).hexdigest()[:16]
    return {"edition":"mind-"+stamp,"scenes":scenes}


def js(value):
    return HEADER+compact(value).replace("<",r"\u003c").replace("\u2028",r"\u2028").replace("\u2029",r"\u2029")+";\n"


def load():
    raw = CATALOG.read_text(encoding="utf8")
    study = json.loads(raw.removeprefix(HEADER).removesuffix(";\n"))
    if (raw!=js(study) or study["edition"]!="mind-"+sha256(compact(study["scenes"]).encode()).hexdigest()[:16]
            or [s["id"] for s in study["scenes"]]!=[p[0] for p in PAIRS]):
        raise ValueError("regenerate catalogue from trial files")
    return study


def render(study=None):
    template = Path(__file__).with_name("preference.html").read_text(encoding="utf8")
    base = (UI/"styles/base.css").read_text(encoding="utf8")
    tokens = base[base.index(":root {"):base.index("body { height:")]
    css = tokens + (UI/"styles/preference.css").read_text(encoding="utf8")
    script = js(load() if study is None else study)+(UI/"views/preference.js").read_text(encoding="utf8")
    bird = "data:image/webp;base64,"+base64.b64encode((UI/"assets/swallow.webp").read_bytes()).decode()
    return template.replace("@STYLES@",css).replace("@SWALLOW@",bird).replace("@STUDY@",script)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--trials",type=Path,help="Folder containing the pinned synthetic trial JSONL files")
    cli.add_argument("--write-catalogue",action="store_true")
    cli.add_argument("--out",type=Path)
    args = cli.parse_args()
    if args.write_catalogue and not args.trials:
        cli.error("regeneration requires --trials")
    if args.trials:
        data = select(args.trials)
        if args.write_catalogue:
            CATALOG.write_text(js(data),encoding="utf8",newline="\n")
        elif data!=load():
            raise ValueError("candidate samples changed")
    html = render()
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_text(html,encoding="utf8",newline="\n")
    print(load()["edition"],len(PAIRS),"scenes,",len(html.encode()),"bytes")


if __name__=="__main__":
    main()
