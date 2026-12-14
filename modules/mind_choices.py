"""Explicit operations that can be resolved locally by picking from a visible receipt.

This is intentionally a narrow grammar. It only produces a question. The later
user tap must select a live member of that exact offer. The normal writer still
owns permissions, capacity, revision, atomicity and the authoritative receipt.
"""
from dataclasses import replace
import datetime as dt
import re
import unicodedata

from mind_context import explicit_targets
from mind_horizon import Horizon
from mind_planner import due_day
from mind_time import dates, durations, origin, DURATION


_MOVE = re.compile(
    r"(?:请)?(?:帮我|替我)?(?:把|将)?(?:今天的)?(?:那|这)(?:一)?(?:个|件|条|项|步)(?:待办|行动|任务)?"
    r"(?:给我)?(?:挪|调|移|改|改期|推|推迟|放)(?:一?下)?到(明天|明日|后天|(?:这|本|下)?(?:周|星期)[一二三四五六日天])(?:去|吧)?[。!]?"
)


def _compact(text):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",text))


def _duration(text,title):
    # A correction of the time *estimate* is not a request to reschedule,
    # edit the title or change a deadline.
    m = re.fullmatch(r"(?:请)?(?:帮我|替我)?(?:把|将)?(?:那条|那个|那项)?[“「\"]?"+
                     re.escape(_compact(title))+
                     r"[”」\"]?,?(?:的)?(?:预计用时|估时|预计时长|时长|用时)(?:请|帮我)?(?:改成|改为|调整为|设为|设成|改)(.+?)[。!]?",text)
    if m and DURATION.fullmatch(m[1]):
        minutes = durations(m[1])
        if len(minutes)==1:
            return minutes[0]


def safe_group(frame,ident):
    # An action selector can never move a second action the user did not see.
    return next((u for u in frame["scheduled"].get(frame["today"],())
                 if u["actionIds"]==[ident] and not u["started"] and u["protection"]!="core"),None)


def _move_choices(frame,match):
    if (frame["policy"]["planning"]=="deny" or frame["today"]!=origin(frame).date().isoformat()):
        return
    # Resolve the destination relative to the original utterance, not the tap.
    target = dates(match[1],frame)[0][1]
    if not 1 <= (dt.date.fromisoformat(target)-dt.date.fromisoformat(frame["today"])).days <= 2:
        return
    groups = frame["scheduled"].get(frame["today"],())
    ids = [i for u in groups for i in u["actionIds"]]
    if not 2<=len(ids)<=8:
        return
    info = {a["id"]:a for a in frame["focus"]}
    if not set(ids)<=info.keys():
        return
    allowed,confirm = [],[]
    for i in ids:
        group = safe_group(frame,i)
        if not group:
            continue
        allowed.append(i)
        due = due_day(info[i]["due_at"],frame["timeZone"])
        if (frame["policy"]["planning"]=="confirm" or
                group["baseline"] and frame.get("floors",{}).get(frame["today"]) or
                due and due.isoformat()<target):
            confirm.append(i)
    label = ("明天" if (dt.date.fromisoformat(target)-dt.date.fromisoformat(frame["today"])).days==1
             else "后天")
    return ids,dict(day=target,label="移到"+label,allowed=allowed,confirm=confirm,
                    draft=f"把引用的这一项移到 {target}，其他安排不动。"),f"今天排的这几项里，你想把哪一项移到{label}？"


def clarification(frame,text,copies):
    if ("current" not in frame or frame.get("entry") or frame.get("refs") or len(text)>320):
        return
    clean = _compact(text)
    match = _MOVE.fullmatch(clean)
    if match and not explicit_targets(frame,text):
        return _move_choices(frame,match)
    if not 2<=len(copies)<=8 or frame["focusOverflow"] or frame["policy"]["actions"]=="deny":
        return
    first = next(a for a in frame["focus"] if a["id"]==copies[0])
    minutes = _duration(clean,first["title"])
    if minutes is not None:
        return copies,dict(minutes=minutes,label=f"改为 {minutes} 分钟",allowed=copies,
                           confirm=copies if frame["policy"]["actions"]=="confirm" else [],
                           draft=f"把引用的这项估时改为 {minutes} 分钟。"),"有同名待办，你想改哪一条？"


def pick(frame,offer):
    if len(frame["refs"])!=1:
        raise ValueError("choose exactly one record")
    ref = frame["refs"][0]
    ident = ref["id"]
    if (ref!={"type":"action","id":ident} or ident not in offer["allowed"] or
            not any(c["kind"]=="action" and c["id"]==ident for c in frame["last"]["cards"])):
        raise ValueError("choice was not offered")
    if "minutes" in offer:
        command = {"type":"editAction","payload":{"actionId":ident,"minutes":offer["minutes"]}}
    else:
        group = safe_group(frame,ident)
        if not group:
            raise ValueError("changed group")
        command = {"type":"moveUnit","payload":{"unitId":group["unitId"],"day":offer["day"]}}
    return command,ident in offer["confirm"]


def secondary_options(plan, count, confirm):
    """Only offer actions derivable from the visible, immutable order."""
    out = {"confirm":confirm}
    if count>1:
        first_day = (next(d["day"] for d in plan["days"] if d["count"]) if "days" in plan else plan["day"])
        out["firstDraft"] = f"只把试排的第一项排到 {first_day}，保留这项的分组，其他不动。"
        if "days" not in plan and not plan.get("timeline"):
            out["swapDraft"] = "把试排的前两项对调看看，先别改计划。"
    return out


def first(plan):
    row = next(d for d in plan.days if d.picked) if isinstance(plan,Horizon) else plan
    a = row.picked[0]
    minutes = a["estimated_minutes"]
    timeline = {**row.timeline,"spans":row.timeline["spans"][:1]} if row.timeline else None
    return replace(row,picked=(a,),floor=min(row.floor,1),minutes=minutes or 0,
                   unknown=int(minutes is None),timeline=timeline)


def swap(plan):
    if isinstance(plan,Horizon) or plan.timeline or len(plan.picked)<2:
        raise ValueError("this plan cannot be reordered without a new calculation")
    return replace(plan,picked=(plan.picked[1],plan.picked[0],*plan.picked[2:]))


def priority_reason(frame,plan,text,reply,voice):
    """Explain a simple priority question using the ordered, dated cards.

    Leave explicit time questions, emotional context, warnings, nonstandard
    requests and compound answers alone. A proposed date isn't a deadline.
    """
    if (not isinstance(reply,str) or not isinstance(text,str) or isinstance(plan,Horizon) or
            not plan.picked or plan.timeline or plan.day!=frame["today"] or
            not re.search(r"先(?:做|处理|干|弄|办|开始|从)|优先|做什么|如何排|怎么排",text) or
            re.search(r"累|撑|困|乏|休息|压力|头疼|焦虑|紧张|担心|难受|状态|心情|体力|情绪|精力|"
                      r"详细|具体|分钟|小时|时间|几点|时长|多久|多少|分配|估|理由|为什么|解释|"
                      r"没有|太多|只做|顺序|如果|除|但|还要|以及|然后|同时|分别|[0-9]",text) or
            re.search(r"冲突|危险|注意|超出|来不及|提醒|不够|不能|放不下|[？?]",reply) or len(text)>70):
        return reply
    action = plan.picked[0]
    if due_day(action.get("due_at"),frame["timeZone"])!=dt.date.fromisoformat(frame["today"]):
        return reply
    if (reply.strip() and not re.search(r"分钟|小时|[0-9]:[0-9]|半小时|填满|用满",reply)
            and re.search("截止|到期|最紧|最急",reply)):
        return reply
    title = next((a["subject"] for a in frame["focus"] if a["id"]==action["id"]
                  and 2<=len(a["subject"])<=16),action["title"])
    subject = "「"+title+"」" if len(title)<=20 and "\n" not in title else "排在前面这项"
    why = subject+"今天截止，先给它留出时间。"
    if len(plan.picked)>1 and voice!="brief":
        if all((d:=due_day(a.get("due_at"),frame["timeZone"])) is not None
               and d>dt.date.fromisoformat(frame["today"]) for a in plan.picked[1:]):
            why += ("后面的还有余地，量力来就好。" if voice=="warm"
                    else "后面的期限还早，可以看余力再做。")
    return why
