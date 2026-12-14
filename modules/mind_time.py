"""Local calendar and duration literals as hints, never as permissions or intent.

The model must decide whether a duration specifies a budget, an estimate, an
appointment or something else. Relative dates bind to the original input clock.
"""
import datetime as dt
import re
import unicodedata
from zoneinfo import ZoneInfo

DIGITS = "零一二三四五六七八九"
NUMBER = r"(?:\d{1,4}|[零一二三四五六七八九十百两]{1,6})"
DURATION = re.compile(
    rf"(?<![\d.])(?:(?P<h>{NUMBER})(?:个)?小时(?:(?P<half>半)|(?P<more>{NUMBER})分(?:钟)?)?"
    rf"|(?P<half_only>半)(?:个)?小时|(?P<q>[一二两三])刻钟|(?P<m>{NUMBER})\s*(?:分钟|min(?:utes?)?\b))",re.I)
DATE = re.compile(
    r"(?<!\d)(?:(?P<year>\d{4})[-/.年])?(?P<month>\d{1,2})[-/.月](?P<day>\d{1,2})(?!\d)[日号]?"
    r"|(?P<relative>大后天|后天|明天|明日|明早|明晚|今早|今晚|今天|今日|昨天|昨日|前天)"
    r"|(?P<week>这|本|下下|下|上上|上)?(?:周|星期|礼拜)(?P<dow>[一二三四五六日天])")
RELATIVE = {"大后天":3,"后天":2,"明天":1,"明日":1,"明早":1,"明晚":1,
            "昨天":-1,"昨日":-1,"前天":-2}


def number(x):
    if x.isascii() and x.isdigit():
        return int(x)
    x = x.replace("两","二")
    for k,v in (("百",100),("十",10)):
        if k in x:
            a,b = x.split(k,1)
            if k in b or len(a)>1:
                raise ValueError("ambiguous number")
            return (number(a) if a else 1) * v + (number(b) if b else 0)
    return int("".join(str(DIGITS.index(c)) for c in x))


def durations(text):
    result = []
    for m in DURATION.finditer(unicodedata.normalize("NFKC",text)):
        try:
            parts = m.groupdict()
            num = lambda k:number(parts[k]) if parts[k] else 0
            v = num("h")*60 + num("more") + num("q")*15 + num("m")
            if m["half"] or m["half_only"]:
                v += 30
            if 0 < v <= 1440:
                result.append(v)
        except ValueError:
            pass
    return result


def origin(frame):
    return dt.datetime.fromisoformat(frame["inputRecordedAt"]).astimezone(ZoneInfo(frame["timeZone"]))


def dates(text, frame):
    first = origin(frame).date()
    result = []
    # In 14:00-15:00 the middle '00-15' is not a month/day literal.
    normalized = unicodedata.normalize("NFKC",text)
    normalized = re.sub(r"(?<!\d)\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}(?!\d)"," ",normalized)
    for m in DATE.finditer(normalized):
        if m["relative"]:
            date = first + dt.timedelta(days=RELATIVE.get(m["relative"],0))
        elif m["dow"]:
            weekday = "一二三四五六日".index(m["dow"].replace("天","日"))
            delta = weekday-first.weekday() + {"下":7,"下下":14,"上":-7,"上上":-14}.get(m["week"],0)
            if not m["week"] and delta < 0:
                delta += 7
            date = first + dt.timedelta(days=delta)
        else:
            date = dt.date(int(m["year"] or first.year),int(m["month"]),int(m["day"]))
        result.append((m[0],date.isoformat()))
    return result


_DUE = re.compile(r"截止|最[晚迟]|期限|交付日|到期|不晚于")
_DUE_SKIP = re.compile(
    r"(?:别|不要|不用|不设|没[有定]?|取消|去掉|无[需]?).{0,10}(?:截止|到期|期限)|"
    r"(?:截止|到期|期限).{0,6}(?:不变|不改|没定|未定|待定|未确定|还不确定)|"
    r"原来|之前是|上次|旧单|写着|提到|假如|如果|能否|据说")
_CLAUSE = re.compile(r"[,。;!?，？！；\n]")


# Ignore quoted titles and forwarded messages for both scope and timing.
LITERAL_QUOTE = re.compile(r"""“[^”]*”|‘[^’]*’|「[^」]*」|『[^』]*』|《[^《》\n]*》|〈[^〈〉\n]*〉|"[^"]*"|'[^']*'""")
_ESTIMATE_LABEL = re.compile(r"(?:预计(?:用时|需要|耗时|时长)?|预估(?:用时|时长)?|估时|估计用时)(?:为|是|约|大约|:)?$")


def stated_estimate(text):
    """One explicitly labelled estimate, not a general duration or authorization.

    Shared between prospective single-step checks and retrospective attribution.
    Ambiguity is not evidence of a mistake. Avoid attributing the time for a
    whole project to its first step, or a number inside material to the sender.
    """
    text = LITERAL_QUOTE.sub("□",unicodedata.normalize("NFKC",text).replace(" ",""))
    if re.search(r"全程|总计|总共|一共|合计|总时长|分成|拆[为成]|先拆|只拆|开头|几步|每[次个项步]|"
                 r"第[一1]步|下一步|先别设|(?:不要|不用|不|别|先不)(?:填|写|设|记)(?:估时|用时|时间)|"
                 r"不确定|未定|不一定|原来|原先|之前|或者|到时再|算了|改[为成]|说错|更正|"
                 r"[他她][说写]|别人|对方|消息里|写着|引用|上面说|如果|假如|假设",text):
        return None
    offered = []
    for clause in _CLAUSE.split(text):
        if re.search("不是|不要|不用|别把|记错",clause):
            continue
        found = list(DURATION.finditer(clause))
        for m in found:
            if not _ESTIMATE_LABEL.search(clause[:m.start()]):
                continue
            if len(found)>1 or not re.fullmatch(r"(?:左右|上下|能做完|能完成|可以完成|可完成|吧)?",clause[m.end():]):
                return None
            offered.extend(durations(m[0]))
    return offered[0] if len(offered)==1 else None


_AVAILABILITY = re.compile(
    r"(?:我)?(?:今天|今日|明天|明日|后天|今晚|现在|这会儿|下午|早上|今天下午|今天上午)?(?:我)?"
    r"(?:还|只|仅|一共|总共)?(?:剩下?|有空|空出?|能用|可用|腾出|抽得出|能抽出|能拿出|有)(?:了|大约|约)?$")


def stated_availability(text):
    """A remaining-time phrase, never an estimate or authorization to schedule.

    Match an entire clause reported in first person. Do not turn quoted
    material, time to an event, another person's availability or a conditional
    into a fact. The stored task may still have a separately stated estimate.
    """
    clean = LITERAL_QUOTE.sub("□",unicodedata.normalize("NFKC",text).replace(" ",""))
    if re.search(r"如果|假如|假设|原来|以前|他说|她说|对方|引文|消息里|写着|还有多久|倒计时|再过|就要|就到",clean):
        return
    values = []
    for clause in _CLAUSE.split(clean):
        m = DURATION.search(clause)
        if not m:
            continue
        prefix,suffix = clause[:m.start()],clause[m.end():]
        if (not _AVAILABILITY.fullmatch(prefix) or
                not re.fullmatch(r"(?:的)?(?:空档|空闲|空余|时间|可用|能用|有空)?(?:了|左右)?",suffix)):
            continue
        if not re.search(r"我|空|可用|能用|腾出|抽|拿出|剩",prefix+suffix):
            continue
        values.extend(durations(m[0]))
    if len(values)==1:
        return values[0]


def deadline_evidence(text, frame):
    """Which local dates can denote a deadline, and is one unambiguous?

    Keep dates attached to the clause that qualifies them. '前台' is a
    place. '前去' admits two readings, never require a write from it.
    Nothing here adds fields, selects a target or grants permission.
    """
    text = LITERAL_QUOTE.sub("□",unicodedata.normalize("NFKC",text))
    clauses = _CLAUSE.split(text)
    if any(re.search(r"(?:别|不要|无须|无需|不用|不设|取消|去掉).{0,7}(?:截止|期限|到期)",s) for s in clauses):
        return set(),False
    possible,clear = set(),set()
    for clause in clauses:
        if _DUE_SKIP.search(clause):
            continue
        try:
            found = dates(clause,frame)
        except (OverflowError,ValueError):
            continue
        for label,day in found:
            prefix = re.escape(label)+r"\s*"
            if _DUE.search(clause) or re.search(prefix+r"(?:[之以]?前(?!台|置|后|面|往|去|一[天日晚])|结束前)",clause):
                possible.add(day)
                if len(found)==1:
                    clear.add(day)
            elif re.search(prefix+r"前去",clause):
                possible.add(day)
    return possible,len(possible)==1 and bool(clear)


_UNCERTAIN = re.compile(
    r"假如|假设|要是|可能|也许|本来|之前|旧的|原定|上次|不确定|待定|还没定|不一定|到时再|"
    r"(?:他|她|别人|对方|同事|老板|朋友|老师)说|转发|邮件|消息里|通知说|引用|据说|"
    r"别提示|别提醒|别给选项|别问|不用问|不提醒|不要提示|不用提示|不设时间|不设日期|"
    r"别设时间|不记时间|不加日期|别加日期|[?？]|吗|要不要|到底|未必|应该|或者|每周|每个星期|"
    r"\d:\d|[零一二两三四五六七八九十\d]点|凌晨|今早|今晚|明早|明晚|早[上晨]|上午|中午|下午|傍晚|夜里|晚上|下班|午夜")
_OBLIGATION = re.compile(r"(?:我|我们)?(?:就|还)?(?:得|务必|必须|一定要|需要|要(?!是|不要|么|求))(?=\w)")


def unresolved_day(text, frame):
    """Single mentioned obligation, no evidence for a deadline.

    May withhold an inferred field and offer an explicit follow-up. Never
    selects a subject, authorizes capture, or overwrites an explicit date.
    Exclude clocks, reported speech, conflicting dates and date corrections.
    """
    text = unicodedata.normalize("NFKC",text).replace(" ","")
    if (_DUE.search(text) or _DUE_SKIP.search(text) or _UNCERTAIN.search(text)
            or LITERAL_QUOTE.search(text) or DURATION.search(text)):
        return
    try:
        found = dates(text,frame)
        if len(found)!=1:
            return
        label,day = found[0]
        if day<origin(frame).date().isoformat() or deadline_evidence(text,frame)[0]:
            return
    except (OverflowError,ValueError):
        return
    prefix,suffix = text.split(label,1)
    if (re.search(r"(?:不|第|或|下个|上个|以前|前一|后一个|可能|不是|他|她|别人|对方|据说|说)$",prefix)
            or not _OBLIGATION.match(suffix)):
        return
    return label,day


def check_capture_deadline(payload, text, frame):
    """One independent new task, shared by compact and general proposals."""
    due = payload.get("dueAt")
    possible,required = deadline_evidence(text,frame)
    if due is None:
        if required:
            raise ValueError("capture time mismatch")
        return
    if not isinstance(due,str) or due[:10] not in possible:
        raise ValueError("capture time mismatch")


def timing_requirements(text, frame):
    """Conservative completeness hints. Never produce a write or infer an object.

    Only a single date or estimate in a clear correction clause can be a check.
    Negations, quotations, several dates and merely scheduled dates stay under
    semantic control. In particular, '下周三做' is not a deadline.
    """
    # Quoted titles and notes are data, not simultaneous edit instructions.
    text = LITERAL_QUOTE.sub("□",unicodedata.normalize("NFKC",text))
    if not re.search(r"说错|更正|纠正|改[为成到下]|修改|改一?下|调整|不对|应该是",text):
        return {}
    try:
        days = dates(text,frame)
        minutes = durations(text)
    except (ValueError,OverflowError):
        return {}
    result = {}
    for clause in _CLAUSE.split(text):
        if re.search("不改|别改|不要|不动|不用|别动|不变|保持|不调整|暂不|假如|如果|能否|原来|之前是|提到|写着",clause):
            continue
        if len(days)==1 and days[0][0] in clause:
            if deadline_evidence(clause,frame)[1]:
                result["itemDueAt"] = days[0][1]
        if len(minutes)==1 and re.search("估时|预计|预估|估计用时|估算用时",clause) and DURATION.search(clause):
            result["minutes"] = minutes[0]
    return result


def validate_correction(commands, required, visible):
    """Fail closed on a missed part of an explicit timing correction.

    Check the standalone action or the owning project as appropriate. A promised deadline
    on an action caption leaves planning wrong. Ask for one corrected proposal
    before committing any part. Allow unchanged values if already true.
    """
    if not required or not commands or any(c["type"] not in ("editAction","editItem") for c in commands):
        return
    actions = {r["id"]:r for r in visible}
    edits = [c["payload"] for c in commands if c["type"]=="editAction"]
    subjects = [c["payload"] for c in commands if c["type"]=="editItem"]
    affected = {p["itemId"] for p in subjects}
    if any(p["actionId"] not in actions for p in edits):
        return
    def subject_key(row):
        return row["id"] if row.get("standalone") else row["item_id"]
    affected.update(subject_key(actions[p["actionId"]]) for p in edits)
    if len(affected)!=1 or len({p["actionId"] for p in edits})>1:
        return
    subject = next(iter(affected))
    if "itemDueAt" in required:
        due = next((row.get("due_at") for row in visible if subject_key(row)==subject),None)
        for p in subjects+edits:
            if "dueAt" in p:
                due = p["dueAt"]
        if not isinstance(due,str) or due[:10]!=required["itemDueAt"]:
            raise ValueError("deadline omitted")
    if "minutes" in required:
        minute = actions[edits[0]["actionId"]]["estimated_minutes"] if edits else None
        for p in edits:
            if "minutes" in p:
                minute = p["minutes"]
        if minute!=required["minutes"]:
            raise ValueError("estimate omitted")

def preserve_date_only(payload, text, frame):
    """Don't turn an explicit calendar date into a guessed minute of the day.

    Limit this to new work and conventional local end-of-day defaults. Neither
    attachments, reschedules nor a stated clock can be reinterpreted here.
    """
    due = payload.get("dueAt")
    if (not isinstance(due,str) or frame.get("fromMaterial") or
            not re.fullmatch(r"\d{4}-\d\d-\d\dT23:59(?::(?:00|59)(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)?",due)):
        return
    literal = unicodedata.normalize("NFKC",text)
    days,clear = deadline_evidence(literal,frame)
    if (not clear
            or re.search(r"\d:\d|[零一二两三四五六七八九十\d][点时]|午夜|夜里|半夜|晚上|傍晚|深夜|当天结束|下班",
                         DURATION.sub(" ",literal))):
        return
    try:
        instant = dt.datetime.fromisoformat(due)
        if instant.tzinfo is not None and instant.astimezone(ZoneInfo(frame["timeZone"])).date()!=instant.date():
            return
    except (KeyError,ValueError,OverflowError):
        return
    if days=={due[:10]}:
        payload["dueAt"] = due[:10]
