"""Check an explicit restriction against the whole proposal.

Quoting the user establishes provenance. It cannot authorize surplus fields
or other commands. Only constrain edits to one already identified target.
These checks cannot select a target, grant authority or supply missing values.
"""
from dataclasses import dataclass
import re
import unicodedata

from mind_context import explicit_targets
from mind_scope import MIXED, QUOTED
from mind_time import dates, durations, DURATION, deadline_evidence


_LIMIT = re.compile(r"(?:只|仅)(?:想|需要|需|用|要)?(?:把|将|改|调|设|动|更[改新正]|编辑|修[正改]|重命名|挪|移|排|安排|给)"
                    r"|(?:其他|其它|其余|别的)(?:内容|字段|部分|事项|信息)?(?:都|先)?(?:不|别|保持|保留)")
_DAY = re.compile(r"(?:放|挪|移|排|安排|改期|推迟|调)(?:进|到|在|至|入)")
_ASSIGN = re.compile(r"(?:(?:改|调|设|换|改名|命名|修改|调整|设置|更新|更名)(?:为|成|叫|至)|写[成为]?|叫)\s*$")
_UNCHANGED = re.compile(r"不改|别改|不变|别动|不动|不调整|保持原|保留原|不要改|原样")
_FIELDS = {
    "minutes":("估时",r"估时|预计用时|预估|估算用时|时长|预计时间|用时"),
    "dueAt":("截止日期",r"截止|期限|最迟|交付日|到期"),
    "title":("标题",r"标题|名字|名称|更名|改名|重命名"),
    "note":("备注",r"备注"),
    "completionCriterion":("完成标准",r"完成标准|完成条件|验收标准"),
    "progress":("进展",r"进展|进度"),
    "outcome":("目标",r"预期结果|预期成果|目标"),
    "day":("计划日",_DAY),
}
_EDIT = {"editAction":"actionId","editItem":"itemId"}


def fields(text):
    return {k for k,(_,pattern) in _FIELDS.items() if re.search(pattern,text)}


# A number elsewhere in the message is evidence, never a waiver of a
# specific veto. Keep the veto independent of the positive edit detector:
# even compound requests and non-exclusive instructions can name exceptions.
_PROTECTED_NAME = "(?:"+"|".join(spec for k,(_,spec) in _FIELDS.items() if k!="day")+")"
_PROTECTED_LIST = rf"{_PROTECTED_NAME}(?:(?:、|和|与|及){_PROTECTED_NAME})*"
_LEAVE = r"(?:请勿|别|不(?:要|用|必|需要)?)(?:再|先|帮我)?(?:改动?|调整|更改|修改|改写|重写|动|碰|删掉|删除|清空)"
_KEEP = re.compile(rf"(?:{_LEAVE})(?:当前|原来|已有|这条|行动|事项|待办)?(?:的)?(?P<after>{_PROTECTED_LIST})"
                   rf"|(?P<before>{_PROTECTED_LIST})(?:都|先|暂时)?(?:{_LEAVE}|保留原样|不变|保持不变|维持原样|照旧)")


def protected_fields(text):
    clean = QUOTED.sub("□",re.sub(r"\s+","",unicodedata.normalize("NFKC",text)))
    return {key for match in _KEEP.finditer(clean) for key in fields(match["before"] or match["after"])}


def quoted_values(text,allowed,*,assignments=False):
    result = {}
    ambiguous = set()
    last = 0
    for match in QUOTED.finditer(text):
        prefix = text[last:match.start()]
        last = match.end()
        clause = re.split(r"[,。;!?，；！？\n]",prefix)[-1]
        if assignments and (_UNCHANGED.search(clause) or re.search("原来|本来|曾经|以前|请勿|不要|不用|历史|如果|假如",clause)):
            continue
        if _ASSIGN.search(prefix) or assignments and re.search("(?:更新|修改|调整|更正).+为\\s*$",clause):
            keys = (fields(clause if assignments else prefix) or allowed) & {"title","note","completionCriterion","outcome","progress"}
            if len(keys)==1:
                key = keys.pop()
                if assignments and key in result:
                    ambiguous.add(key)
                result[key] = match[0][1:-1].strip()
    return {k:v for k,v in result.items() if k not in ambiguous}


# An object can be mentioned precisely because it should be left out.
# Match complete names in their own clause, never the contents of a forwarded
# quote. This can narrow a preview or veto a write, never authorize one.
_NO = r"(?<!不是)(?:别|不要|不必|不再|不用|请勿|不)"
_JOIN = r"(?:再|暂时|先|也|就|都|只|帮我|给我|今天|明天|后天|今晚|周[一二三四五六日天]){0,4}"
_ASSIGN_DAY = r"(?:排|安排|放回|放进|塞回|放到|加回|加到|放入|加进|补回|动)"
_OMIT = re.compile(
    rf"§{_JOIN}{_NO}{_JOIN}{_ASSIGN_DAY}|{_NO}{_JOIN}(?:把|将)§{_JOIN}{_ASSIGN_DAY}"
    rf"|{_NO}{_JOIN}{_ASSIGN_DAY}(?:上|回|入|进|到)?{_JOIN}§"
    r"|除(?:了)?§(?:以外|之外|外|[，,。]|$)|§(?:除外|先放着|先不动|留在待安排)")
_PLACE = re.compile(r"排回|放回|加回|放进|排(?:进|入|在|到|上|一下|期)|安排|试排|怎么排|能排|加到")
_ANCHOR = re.compile(r"这(?:个|一)?(?:条|项|步|件)|它")


def placement_limits(frame,text):
    """Bind only unambiguous vetoes to a known day or the current request.

    Set-aside is an inference from a real unscheduling. Exclusion is an
    explicit user constraint. A positive mention may lift only the former.
    """
    if frame.get("fromMaterial") or not frame.get("focus"):
        return
    raw = re.sub(r"\s+","",unicodedata.normalize("NFKC",text)).replace("§","□")
    if not frame.get("setAside") and not re.search("除|别|不|请勿|待安排|先放",raw):
        return
    refs = {r["id"] for r in frame["refs"] if r["type"]=="action"}
    named = {}
    for action in frame["focus"]:
        name = re.sub(r"\s+","",unicodedata.normalize("NFKC",action["title"]))
        if len(name)>=2 and name in raw:
            named.setdefault(name,set()).add(action["id"])
    selected = set()
    excluded = {}
    for name,ids in list(named.items())+([("",refs)] if len(refs)==1 else []):
        clean = QUOTED.sub(lambda m:"§" if name and m[0][1:-1]==name else "□",raw)
        if name:
            clean = clean.replace(name,"§")
        else:
            clean = _ANCHOR.sub("§",clean)
            if "§" not in clean and not named:
                clean = "§"+clean
        for part in re.split(r"[,。;!?]",clean):
            if "§" not in part:
                continue
            if _OMIT.search(part):
                try:
                    days = {day for _,day in dates(part,frame)}
                except (ValueError,KeyError,OverflowError):
                    days = set()
                if not days and len(frame.get("mentionedDays",()))==1:
                    days.update(frame["mentionedDays"])
                for day in days or {"*"}:
                    excluded.setdefault(day,set()).update(ids)
            elif (len(ids)==1 and (not name or (_PLACE.search(part) and not re.search(
                    "转述|别人|同事说|他说|她说|别把|不要|不想|没说|不一定|尚未|没有要求",part)))):
                selected.update(ids)
    if excluded:
        frame["excluded"] = {day:sorted(ids) for day,ids in excluded.items()}
    for day,held in frame.get("setAside",{}).items():
        frame["setAside"][day] = [i for i in held if i not in selected]


def check_edits(commands,frame,text):
    """Check the proposed fields independently of a model's authorization quote.

    A supplied value is necessary evidence for a direct replacement, never
    sufficient authorization. Existing target, time, policy and approval checks
    still apply. Explicit contradictions can be repaired. An inferred rewrite
    without an exact value can still be useful, but show it before overwriting.
    """
    edits = [c for c in commands if c["type"] in _EDIT]
    if not edits or frame.get("fromMaterial"):
        return False  # Material already requires review of the whole batch.
    clean = QUOTED.sub("□",unicodedata.normalize("NFKC",text))
    single = len(explicit_targets(frame,text))==1 and len(frame.get("refs",()))<=1
    positive = ",".join(c for c in re.split(r"[,。;!?\n]",clean) if not _UNCHANGED.search(c))
    labels = fields(positive)
    literal = quoted_values(text,set(),assignments=True) if single else {}
    minutes = set(durations(positive))
    deadlines,clear = deadline_evidence(positive,frame)
    clock = re.search(r"\d:\d|[零一二三四五六七八九十\d]点|上午|下午|中午|晚上|午夜|下班",clean)
    seen,unsourced,touched = set(),set(),set()
    other = [c["type"] for c in commands if c["type"] not in _EDIT]
    for cmd in edits:
        kind,p = cmd["type"],cmd["payload"]
        for key in p.keys()-{_EDIT[kind]}:
            value = p[key]
            slot = (kind,p.get(_EDIT[kind]),key)
            if slot in touched:
                raise ValueError("excess effect")
            touched.add(slot)
            seen.add(key)
            if key=="title" and single:
                item_title = re.search(r"事项(?:的)?(?:名称|标题|名字)|给事项改名",positive)
                action_title = re.search(r"(?:行动|待办)(?:的)?(?:名称|标题|名字)",positive)
                if bool(item_title)!=bool(action_title) and bool(item_title)!=(kind=="editItem"):
                    raise ValueError("excess effect")
            if key in literal:
                if value!=literal[key]:
                    raise ValueError("incorrect literal")
                continue
            if value in (None,""):
                verified = key in labels and re.search(r"清空|清除|去掉|取消|删掉|抹掉|留空|移除",clean)
            elif key=="minutes":
                verified = type(value) is int and value in minutes
                if not verified and minutes and (key in labels or single and not labels):
                    raise ValueError("incorrect literal")
            elif key=="dueAt":
                verified = isinstance(value,str) and value in deadlines and not clock
                if not verified and clear and not clock:
                    raise ValueError("incorrect literal")
            else:
                # Model-supplied new wording, summaries and generated content
                # don't become user-authored just because the target is known.
                verbatim = isinstance(value,str) and value.strip() and value in text
                implicit = (verbatim and key in ("title","progress") and not DURATION.fullmatch(value)
                            and (not labels or key=="title" and _ASSIGN.search(text.split(value)[0])))
                verified = verbatim and value not in literal.values() and (key in labels or implicit)
            if not verified:
                unsourced.add(key)
    if literal.keys()-seen:
        raise ValueError("incorrect literal")
    # For a direct copy, a second unrelated change merits a retry, even when
    # the user didn't spell out "only". Don't guess the meaning of broader
    # delegated work or relative edits. Allow a review instead.
    if single and unsourced-labels and (seen-unsourced or labels or _PLACE.search(positive)):
        raise ValueError("excess effect")
    if other:
        if set(other)<={"schedule","moveUnit","unschedule","reorderPlan"} and _PLACE.search(positive):
            return bool(unsourced)
        if (single and not unsourced and
                not re.search("拆|建|加|留|分[成解]|继续|安排|挪|排|退回|取消|暂缓|恢复|记住|删除",positive)):
            raise ValueError("excess effect")
        return True
    return bool(unsourced)


def constraints(text,frame,timing):
    """A named field limits scope even when there is no unambiguous value."""
    if frame.get("fromMaterial") or len(text)>512:
        return
    masked = QUOTED.sub("□",text)
    cleaned = re.sub(r"\s+","",unicodedata.normalize("NFKC",masked))
    if MIXED.search(cleaned):
        return
    narrow = bool(_LIMIT.search(cleaned))
    if not narrow and not _DAY.search(cleaned):
        return
    refs = [r for r in frame["refs"] if r["type"] in ("action","item")]
    selected = explicit_targets(frame,text)
    if len(refs)>1 or (len(selected)!=1 and not refs):
        return
    target = selected[0] if len(selected)==1 else {}
    action,item = target.get("id"),target.get("item_id")
    title_owner = "editAction"
    if refs:
        if refs[0]["type"]=="action":
            action = refs[0]["id"]
        else:
            item = refs[0]["id"]
            title_owner = "editItem"
    positive = " ".join(c for c in re.split(r"[,。;!?]",cleaned) if not _UNCHANGED.search(c))
    if re.search("归档|还要|多加|新建|添加|新增|删除|移除|拆[分解]|拆出|留个|换掉",positive):
        return
    if re.search("事项(?:的)?(?:名称|标题|名字)|给事项改名",positive):
        title_owner = "editItem"
    allowed = fields(positive) if narrow else set()
    allowed.discard("day")
    # A duration explicitly assigned to an action's estimate is a named
    # change too. A free-standing "预计还要..." is not an assignment.
    if narrow and "minutes" in timing and any(
            re.search(r"(?:^| |行动|待办|这项|这步)预计(?:改|调|设|换|修改|调整|设置|更新)(?:为|成|至)$",
                      positive[:m.start()]) for m in DURATION.finditer(positive)):
        allowed.add("minutes")
    values = quoted_values(text,allowed) if narrow else {}
    if "minutes" in allowed:
        assigned = [m[0] for m in DURATION.finditer(positive) if _ASSIGN.search(positive[:m.start()])]
        if len(assigned)==1 and len(parsed:=durations(assigned[0]))==1:
            values["minutes"] = parsed[0]
        elif "minutes" in timing:
            values["minutes"] = timing["minutes"]
    if "dueAt" in allowed and "itemDueAt" in timing:
        values["dueAt"] = timing["itemDueAt"]
    if _DAY.search(positive) and not re.search("截止|期限|日程|到期|以[前后]|之前|之外|除外|不要|别排|不排",cleaned):
        try:
            occurrences = dates(cleaned,frame)
        except (ValueError,OverflowError,KeyError):
            occurrences = []
        if len(occurrences)==1:
            values["day"] = occurrences[0][1]
            if narrow:
                allowed.add("day")
    if not allowed and "day" not in values:
        return
    return Bound(action,item,target.get("unit_id"),title_owner,allowed,values)


@dataclass(frozen=True)
class Bound:
    action: str | None
    item: str | None
    unit: str | None
    title_owner: str
    allowed: set
    values: dict

    def hint(self):
        if self.allowed:
            names = "、".join(label for k,(label,_) in _FIELDS.items() if k in self.allowed)
            return "本轮只改"+names+"。核对对象与原值，不附加其他字段或操作。"
        return "核对用户明确指定的计划日期。"

    def check(self,commands):
        seen = set()
        for command in commands:
            kind,p = command["type"],command["payload"]
            if kind in ("moveUnit","schedule"):
                if "day" in self.values and p.get("day")!=self.values["day"]:
                    raise ValueError("incorrect literal")
                if self.allowed and ("day" not in self.allowed or "day" in seen or
                        (kind=="schedule" and p.get("actionIds")!=[self.action]) or
                        (kind=="moveUnit" and p.get("unitId")!=self.unit)):
                    raise ValueError("excess effect")
                seen.add("day")
            elif self.allowed:
                key = _EDIT.get(kind)
                if not key or p.get(key)!=(self.item if key=="itemId" else self.action):
                    raise ValueError("excess effect")
                for field in set(p)-{key}:
                    if field not in self.allowed or field in seen or field=="title" and kind!=self.title_owner:
                        raise ValueError("excess effect")
                    if field in self.values:
                        value = p[field]
                        if field=="dueAt" and isinstance(value,str):
                            value = value[:10]
                        if value!=self.values[field]:
                            raise ValueError("incorrect literal")
                    seen.add(field)
        if self.allowed and (self.allowed & self.values.keys())-seen:
            raise ValueError("incorrect literal")
