"""Feasibility certificate for a single window expressly offered by the user.

A proposal is still a day assignment. The clock spans are examples, never appointments.
Existing groups are kept together and in order. Unknown time cannot be treated as zero.
"""
from dataclasses import dataclass
import datetime as dt
import math
import re
import unicodedata
from zoneinfo import ZoneInfo

from mind_time import DATE, dates, number

NUM = r"(?:\d{1,2}|[一二三四五六七八九十零两]{1,3})"
HALF = r"(?:凌晨|早上|上午|下午|晚上|傍晚|中午)?"
TIME = rf"{NUM}(?::[0-5]\d|[点时](?:半|{NUM}分?)?)"
INTERVAL = re.compile(rf"(?<![\d:])({HALF})({TIME})(?:到|至|[-–—~～])({HALF})({TIME})(?![\d:])")
OPEN = re.compile("有空|空闲|空着|有时间|能做事|能干活|能工作|可以工作|可以专心|能用来|能拿来|可用")
NEGATIVE = re.compile("原来|取消了|不确定|可能|如果|假如|说不准|没空|不一定|不再|没有|没时间|不方便|没法|不空|额外|另有|另外还有")
# Restrict the exact search only on calendars with an unusually large frontier.
MAX_GAPS = 8
MAX_STATES = 512


def clock(value):
    return f"{value//60:02d}:{value%60:02d}"


def span(a,b):
    return clock(a)+"–"+clock(b)


def minute(half, text):
    h, m = re.split("[:点时]",text)
    h = number(h)
    m = 30 if m=="半" else number(m.rstrip("分")) if m else 0
    if half and h<=12:
        if half in ("下午","晚上","傍晚","中午") and h<12:
            h += 12
        elif half=="凌晨" and h==12:
            h = 0
    if h>24 or m>=60 or (h==24 and m):
        raise ValueError("ambiguous time")
    return h*60+m


def stated(frame,text):
    if "current" not in frame or not OPEN.search(text):
        return None
    clean = re.sub(r"\s+","",unicodedata.normalize("NFKC",text))
    matches = list(INTERVAL.finditer(clean))
    if len(matches)!=1 or NEGATIVE.search(clean) or re.search("[“”「」『』《》\"‘’]",clean):
        return None
    match = matches[0]
    # A lecture mentioned elsewhere in a message is not an offer of free time.
    left = re.split("[，,。?!！？；;]",clean[:match.start()])[-1]
    right = re.sub("^(?:我(?:自己|本人)?)?(?:才|都|正好)?","",clean[match.end():])
    prefix = DATE.sub("",left)
    # An unmarked speaker may be the user. A named person, venue or quote
    # may not. Keep ambiguous statements available to human discussion.
    if (not re.fullmatch(r"(?:我(?:自己|本人)?的?|本人)?(?:就|只有|只在|只能|只剩|仅在|只)?"
                         r"(?:(?:有空|空闲|可用)(?:时间|时段)?(?:是|为|只有|:)?)?(?:在|从)?",prefix)
            or re.search(r"^(?:有空|空闲|有时间|能做事|可以工作)(?:吗|么|的[人是]|不|没|[?？])",right)):
        return None
    if not (OPEN.match(right) or re.search(r"(?:有空|空闲|可用)(?:时间|时段)?(?:是|为|只有|从|:)?$",left)):
        return None
    try:
        period,a,other,b = match.groups()
        start,end = minute(period,a),minute(other or period,b)
        days = set(frame.get("mentionedDays",())) | {day for _,day in dates(text,frame)}
        if len(days)!=1 or end<=start:
            return None
        day = days.pop()
        facts = frame["current"]["planningFacts"]
        if not any(d["day"]==day for d in facts["dailyFacts"]):
            return None
        return build(frame,day,start,end)
    except (ValueError, OverflowError):
        return None


def build(frame,day,start,end):
    zone = ZoneInfo(frame["timeZone"])
    midnight = dt.datetime.fromisoformat(day+"T00:00:00").replace(tzinfo=zone)
    bounds = [midnight+dt.timedelta(minutes=m) for m in (start,end)]
    # A skipped hour or a repeated local clock needs explicit offsets.
    if len({t.replace(fold=i).utcoffset() for t in bounds for i in (0,1)})!=1:
        return None
    utc = dt.timezone.utc
    origin = bounds[0].astimezone(utc)

    def offset(value):
        stamp = dt.datetime.fromisoformat(value)
        if not stamp.tzinfo:
            raise ValueError("offset required")
        return start + (stamp.astimezone(utc)-origin).total_seconds()/60

    first = max(start,math.ceil(offset(frame["asOfStamp"])))
    blocks = []
    tentative = False
    for event in frame["current"]["planningFacts"]["calendarEvents"]:
        if event["status"]=="cancelled":
            continue
        a,b = max(first,math.floor(offset(event["starts_at"]))),min(end,math.ceil(offset(event["ends_at"])))
        if a<b:
            blocks.append((a,b))
            tentative |= event["status"]!="confirmed"
    gaps = []
    cursor = first
    for a,b in sorted(blocks):
        if a>cursor:
            gaps.append((cursor,a))
        cursor = max(cursor,b)
    if cursor<end:
        gaps.append((cursor,end))
    return Window(day,midnight,start,end,first,tuple(gaps),tentative,
                  tuple(frame.get("scheduled",{}).get(day,())))


@dataclass(frozen=True)
class Window:
    day: str
    midnight: dt.datetime
    start: int
    end: int
    first: int
    gaps: tuple
    tentative: bool
    groups: tuple

    @property
    def total(self):
        return sum(b-a for a,b in self.gaps)

    @property
    def longest(self):
        return max((b-a for a,b in self.gaps),default=0)

    def facts(self):
        return {"day":self.day,"offered":span(self.start,self.end),
                "continuousMinutes":self.longest,"totalFreeMinutes":self.total,
                "freeSpans":[{"time":span(a,b),"minutes":b-a} for a,b in self.gaps[:MAX_GAPS]],
                "longestSpans":[span(a,b) for a,b in self.gaps if b-a==self.longest][:3],
                "more":len(self.gaps)>MAX_GAPS,"elapsed":self.first>=self.end,
                "includingTentative":self.tentative,
                "meaning":"空档已扣除日程及过去的时间，未扣行动。时刻仅为建议，采用后只按日保存，不能新建日程。"}

    def notice(self):
        if self.first>=self.end:
            return "给出的时段已经过去"
        note = f"{span(self.start,self.end)} 内空档共 {self.total} 分钟，最长连续 {self.longest} 分钟"
        if self.tentative:
            note += "，暂定日程也已避开"
        return note

    def deadline(self,value):
        # Overdue tasks remain actionable. Only a precise, still-live deadline
        # within this workday can narrow an interval.
        if value and len(value)>10:
            t = dt.datetime.fromisoformat(value).astimezone(self.midnight.tzinfo)
            if t.date()==self.midnight.date():
                return t.hour*60+t.minute
        return self.end

    def reserve(self):
        """Reserve pending work in current order. Do not backfill holes before it."""
        cursor = 0
        for g in self.groups:
            if g["unknown"]:
                return (), "已有安排用时待定"
            if not g["actionIds"]:
                continue
            due = min((self.deadline(d) for d in g["due"]),default=self.end)
            for a,b in self.gaps:
                finish = max(a,cursor)+g["minutes"]
                if finish<=min(b,due):
                    cursor = finish
                    break
            else:
                return (), "按现有顺序，原计划就缺一段连续时间，暂不追加"
        return tuple((max(a,cursor),b) for a,b in self.gaps if b>cursor), None

    def pack(self,candidates,slots,budget):
        """Bounded multiple knapsack with an explicit chronological witness.

        Process by deadline. Inside a gap, earliest-deadline ordering preserves
        feasible placements. At equal used capacity per gap and group count,
        strictly inferior states cannot improve a later choice.
        """
        gaps, warning = self.reserve()
        notices = [self.notice()]
        if warning:
            notices.append(warning)
        if not slots or not budget or not gaps or not candidates:
            return (),None,notices
        limited = len(gaps)>MAX_GAPS
        if limited:
            gaps = sorted(sorted(gaps,key=lambda x:x[0]-x[1])[:MAX_GAPS])
        # keys are (number placed, absolute local end in each gap).
        initial = tuple(a for a,_ in gaps)
        states = {(0,initial):((0,0,0,0),0,())}
        def rank(row):
            value,cost,steps = row
            return value,-cost,tuple(-s for s,_,_ in sorted(steps))
        for i in sorted(range(len(candidates)),key=lambda i:self.deadline(candidates[i][0]["due_at"])):
            action,gain = candidates[i]
            duration = action["estimated_minutes"]
            due = self.deadline(action["due_at"])
            if not duration or duration>min(self.longest,budget):
                continue
            # Iterate over a snapshot, not updated states, so each action is unique.
            for (n,ends),(value,cost,steps) in list(states.items()):
                if n>=slots or cost+duration>budget:
                    continue
                for j,t in enumerate(ends):
                    finish = t+duration
                    if finish>min(due,gaps[j][1]):
                        continue
                    target = (n+1,ends[:j]+(finish,)+ends[j+1:])
                    score = tuple(a+b for a,b in zip(value,gain))
                    if target not in states or score>states[target][0]:
                        states[target] = (score,cost+duration,steps+((t,finish,i),))
            if len(states)>MAX_STATES:
                limited = True
                by_score = sorted(states,key=lambda k:rank(states[k]),reverse=True)
                states = {k:states[k] for k in by_score[:MAX_STATES-1]+[(0,initial)]}
        if limited:
            notices.append("组合较多，只比较了部分排法")
        steps = sorted(max(states.values(),key=rank)[2])
        if not steps:
            if budget>=min(a["estimated_minutes"] for a,_ in candidates):
                notices.append("按现有顺序和截止时间，没有合适的连续空档")
            return (),None,notices
        picked = tuple(candidates[i][0] for _,_,i in steps)
        witness = {"spans":[span(a,b) for a,b,_ in steps],
                   "startsAt":(self.midnight+dt.timedelta(minutes=steps[0][0])).isoformat()}
        return picked,witness,notices
