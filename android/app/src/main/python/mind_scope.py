"""Conservative scope checks for existing records. None of these rules can grant a write.

A verbatim substring is useful provenance, but it does not prove that user
granted access to the particular row a model picked. Restrict the proposal on
conflict, and ask for normal confirmation for a plausible unanchored edit.
"""
import re
import unicodedata

from mind_context import explicit_targets
from mind_time import LITERAL_QUOTE as QUOTED

# Deliberately narrow. Mixed "discuss A, but actually do B" remains a model
# decision with a review of the proposed changes, never implicit consent.
DISCUSS = re.compile(r"只解释|(?:不需要|请勿|不要|暂不|先不|别)(?:替我|帮我)?录入|只(?:是)?(?:想|要)?(?:随口)?(?:说说|聊聊?|讨论|商量)|(?:只|先)给(?:我)?(?:建议|方案)|"
                     r"(?:不做|不要|先别|别)(?:做)?任何(?:操作|改动|修改)|(?:不|别|暂不|先不)(?:实际)?(?:执行|操作)(?:[。！?，]|$)")
CREATE = re.compile(r"(?:新建|创建|新增|新加|新记|建|添加|加|记下?|记录)(?:上|一|下)?(?:[个条件项份笔张]|条新|个新)?"
                    r"(?:新(?:的)?)?(?:待办|事项|行动|任务|想法)|(?:请|帮我|替我)记[：:]")
# A denial is local to the operation it qualifies. It cannot grant anything
# else, and a quoted title or forwarded message cannot lift it.
_DENY_CREATE = re.compile(
    r"(?:请勿|无需|别|不(?:用|想|要|需要|必)?)(?:再|先|直接)?(?:你|替我|帮我|给我)?(?:再|直接)?"
    r"(?:创建|新建|新增|新加|新记|建|添加|加|记下?|记录)(?:上|一|下)?(?:[个条件项份笔张])?(?:新(?:的)?)?"
    r"(?P<object>待办|行动|任务|事项|想法)")
MIXED = re.compile(r"(?:同时|另外|然后|顺便|但|不过|再帮|并且|还要|也请|另请|并请).{0,16}"
                   r"(?:帮我|新建|新增|记|加|调|改|编辑|换|挪|移|退|删|挂起|暂缓|排|放)")
EDIT = re.compile(r"(?<![别不没])(?:改为|改成|改到|修改|改名|更正|纠正|改一?下|换成|调整|编辑|补到|追加到|更新|延期|重开|恢复)")
UNSET_TIME = re.compile(r"(?:时[间段长]|几点|开始|结束|起止|日期|开场).{0,12}"
                        r"(?:不清楚|不明|没(?:有)?(?:确|决|说)?定|不确定|未定|待定|再定|[要得需]等|等通知|没通知)")
# A wish for an executable step does not necessarily reserve a date for it.
FEASIBLE = re.compile(r"(?:今天|明天|现在|当天|本周|后天|周[一二三四五六日])(?:就|也)?(?:可以|能|适合|可)(?:够)?"
                      r"(?:做|开始|启动|动手|完成|执行|试|推进)")
WANTS_PLAN = re.compile(r"(?:排到|排进|放进|放入|放到|列入|安排到|加到|排期|请安排|帮我安排|替我安排|直接排)")
DECLINES_PLAN = re.compile(r"(?:^|[，,。；;！!])(?:目前|现在)?(?:暂时|暂|先)?(?:别|不|不用|不要|无需|不必|请勿|不需要)"
                           r"(?:你|替我|给我|帮我)?(?:排期|安排|排(?:时间|日子|日程|日期|[，,。；;]|$))")
EXISTING = {"editAction":"actionId","editItem":"itemId","suspend":"itemId",
            "setItemScope":"itemId","resume":"itemId","moveUnit":"unitId","unschedule":"unitId"}
KEEP_WORDS = re.compile(r"都别动|保留|其他|其余|除了|以外|全部|一起|所有|整天")


_DELIBERATE = re.compile(
    r"合适吗|合理吗|是否合适|合不合适|值不值得|要不要|该不该|有没有必要|是不是要|会不会|"
    r"(?:有|会有|会)(?:什么|啥)(?:影响|结果|区别|后果|变化)|会怎样|来得及吗|"
    r"(?:什么意思|啥意思|怎么理解|怎么解读)|(?:还没|尚未)(?:决定|想好)|"
    r"(?:如果|要是|假如|假设|设想|假定).{0,100}(?:[?]|呢|能少|可以省|还够|多长|多久)|"
    r"(?:算了|先不动|先不改)[,。!]*(?:先)?(?:暂时)?(?:保持原样|不改了|不用改了)?[。!]*$")
_DELEGATE = re.compile(r"(?:[。!,?]|^)(?:那就|那|就|不过|但是|然后|另)?(?:现在|这次|还是|先)?"
                       r"(?:麻烦|请|直接|帮我|替我|给我)(?:先|你|帮我|直接|替我|把|将)*"
                       r"(?!.{0,2}(?:分析|评估|说说|看看|估计|解释|考虑|讨论|建议|回答|想想))"
                       r".{0,26}(?:新增|添加|记下|录入|设为|改成|改为|改到|换成|编辑|排到|排在|安排|挪到|移到|退回|取消)")


# An uncertainty can be the object of a task, not a condition on doing it.
# Recognize only a separate, positive creation clause. A question, a veto,
# a hypothetical conditional or a mixed change still has the normal safeguards.
_CREATE_CLAUSE = re.compile(r"(?:^|[。!,;])(?:那就|现在|希望你|先|另外|请)?(?:帮我|替我|给我|请)?(?:先|直接)?"
                            r"(?:新建|新增|新加|新记|建|添加|加|记下?|记录)(?:上|一|下)?"
                            r"(?:[个条件项份笔张])?(?:新(?:的)?)?(?:待办|事项|行动|任务)")


def deliberation(text):
    # A later, separate assignment needs review when it follows a
    # hypothetical question. Polite direct requests are unaffected.
    found = _DELIBERATE.search(text)
    if found:
        # Declining a date does not withdraw a separate request to create an action.
        assignment = DECLINES_PLAN.sub("",text)
        if (_CREATE_CLAUSE.search(text) and not DISCUSS.search(text)
                and not re.search(r"如果|要是|假如|假设|还没决定|不要(?:建|加|记)|先不|先别|算了|保持原样|"
                                  r"合适吗|可以吗|合理吗|好吗[?]|[?]",assignment)
                and found[0] in ("会不会","要不要","是不是要","值不值得")
                and re.search("验证|确认|核对|了解|试试|看看|调研|测试|检查|判断|比较|调查",text)):
            return None
        return "mixed" if _DELEGATE.search(text,found.end()) else "discussion"


def surface(text):
    return QUOTED.sub("□",unicodedata.normalize("NFKC",text).replace(" ",""))


PLAN_WRITES = frozenset({"schedule","unschedule","moveUnit","reorderPlan","setDirection",
                         "createCalendar","editCalendar","cancelCalendar"})
# Explicit simulation, deferred consent, or an effect question is stronger
# than any action verb inside the plan being considered.
_TRIAL = re.compile(
    r"试排|预排|试着(?:安)?排|排(?:一[版下])?(?:给我|来|出来)?看看|排给我看|试算|模拟|草案|"
    r"(?:排|安排|放[到在回]|调到|挪到|换到).{0,18}(?:会怎样|怎么样|行不行|行吗|合不合适|合适吗|能放下吗)|"
    r"(?:等我|我|等)(?:确认|点头|同意|选好|说好|拍板)(?:了|过)?(?:才|再|后)|"
    r"(?:先别|别|不要|先不|暂不)(?:实际|直接|真的)?(?:动计划|改计划|写入|执行|落地|保存安排)")
_LOOK = re.compile(
    r"先(?:请|给我|让[我咱]|帮我)?(?:看看|看一?版|看一?下|预览|看方案)|"
    r"(?:只|先)(?:想|要|给我|给|出|做|拟|看)?(?:个|一份|一版)?(?:建议|方案|预览)|"
    r"(?:怎么排|如何排|有什么能排|怎么安排|给我?个方案|看看能不能排)(?:[?。!,;]|$)")
_PLANNING = re.compile(
    r"试排|预排|安排|计划|排[进到在一给上好的期]|(?:试着|再|就|怎么|如何|能|该)排|"
    r"放[回到在]|挪到|移到|试算|保底|调到|待安排")
# Referencing an existing preview in an actual acceptance is different from
# asking for a new one. Neither this test nor this string authorizes a write.
_ADOPT = re.compile(
    r"(?:就|直接)?(?:按|照|采用|采纳|同意|接受)(?:照)?(?:刚才|之前|上次|上面|这份|这个|那份|你的)?"
    r"(?:的)?试排(?:结果|方案|的)?(?:全部|直接|都|来|执行|安排|排|放|确定|吧|[。!,]|$)")
_REVIEW_LATER = re.compile(r"先试|只试|只看|先看|先别|暂不|别动|不改|待我|等我|确认后|点头|如果|假如|合适吗|[?]")
_ACTION_AFTER = re.compile(r"(?:^|[,。;]|能放下的|能排的)(?:那就|就|请|现在|先)?(?:帮我|替我|给我)?(?:直接|实际|就)"
                           r"(?:安排|排|放|执行|应用|采用|确认|写入|挪)")
_NEVER_TRY = re.compile(r"(?:不用|无需|不必|不要|别再)试排")
_REQUEST = r"(?:^|[。!,;])(?:同时|先|另外|还要|并|顺便)?(?:帮我|请|替我|给我)?(?:先|暂时|长期|直接)?"


def preview_limits(text,has_previous):
    """None means no additional limit. An empty set means no writes.

    A separate capture, fact, or edit is considered only if independently
    requested. The regular permission and target checks still apply.
    """
    plain = surface(text)
    if not _PLANNING.search(plain):
        return
    if has_previous and _ADOPT.search(plain) and not _REVIEW_LATER.search(plain):
        plain = _ADOPT.sub("",plain)
    if _NEVER_TRY.search(plain) and _ACTION_AFTER.search(plain) and not _REVIEW_LATER.search(plain):
        plain = _NEVER_TRY.sub("",plain)
    if not _TRIAL.search(plain):
        look = _LOOK.search(plain)
        if not look or _ACTION_AFTER.search(plain,look.end()):
            return
    allowed = set()
    if _CREATE_CLAUSE.search(plain) or re.search(_REQUEST+r"(?:记下|录入|存为|保存为)",plain):
        allowed.update(("createItem","createSingleAction","decompose"))
    if re.search(_REQUEST+r"记住",plain):
        allowed.update(("setMethod","setKnowledge"))
    if re.search(_REQUEST+r"(?:改名|改估时|更新进展)",plain):
        allowed.update(("editItem","editAction"))
    return frozenset(allowed)


def scope_hint(text):
    text = surface(text)
    if _DENY_CREATE.search(text):
        remaining = _DENY_CREATE.sub("",text)
        if DISCUSS.search(remaining) or deliberation(remaining)=="discussion":
            return "discussion"
        if (EDIT.search(remaining) or CREATE.search(remaining) or
                re.search("改|换|排|挪|拆|留|记|暂缓|恢复|补到|撤|取消|删|加入|添加|日程|提醒|设置",remaining)):
            return "mixed"
        return "discussion"
    if question := deliberation(text):
        return question
    if (re.search("日历|日程",text) and UNSET_TIME.search(text)
            and not re.search("待办|任务|想法|行动|取消|改名|只改|改地点|改备注",text)):
        return "unresolved_time"
    if MIXED.search(text):
        return "mixed"
    if DISCUSS.search(text) or re.fullmatch(r"(?:今天|现在|这次)?(?:先不改|先不动|保持原样)[。!]*",text):
        return "discussion"
    if CREATE.search(text) and not EDIT.search(text):
        return "capture"
    return None


def review_needed(commands, frame, text, hint):
    """Check after validating aliases and observed identifiers, before applying any commands."""
    if hint=="discussion":
        raise ValueError("discussion only")
    veto = {m["object"] for m in _DENY_CREATE.finditer(surface(text))}
    if veto:
        for command in commands:
            payload = command["payload"]
            if command["type"] in ("createItem","createSingleAction"):
                idea = payload.get("status")=="suspended"
                if ("事项" in veto or (idea and "想法" in veto) or
                        (not idea and veto.intersection({"行动","任务","待办"}))):
                    raise ValueError("capture declined")
            if command["type"] in ("decompose","replaceActions") and veto.intersection({"待办","行动"}):
                raise ValueError("capture declined")
    if any(c["type"]=="schedule" for c in commands):
        normalized = unicodedata.normalize("NFKC",text).replace(" ","")
        if ((FEASIBLE.search(normalized) or DECLINES_PLAN.search(normalized)) and
                not WANTS_PLAN.search(DECLINES_PLAN.sub("",normalized))):
            raise ValueError("unrequested scheduling")
    selected = explicit_targets(frame,text)
    ids = {"itemId":{x["item_id"] for x in selected},
           "actionId":{x["id"] for x in selected},
           "unitId":{x["unit_id"] for x in selected if x.get("unit_id")}}
    refs = {(r["type"],r["id"]) for r in frame["refs"] if r["type"] in ("action","item")}
    ids["itemId"].update(i for k,i in refs if k=="item")
    ids["actionId"].update(i for k,i in refs if k=="action")
    prior = frame.get("last",{}).get("cards",[])
    if not refs and len(prior)==1 and prior[0]["kind"]=="item" and re.search("刚才|上个|上一[个件条项]|那个|这个|这件|它",text):
        ids["itemId"].add(prior[0]["id"])
    if not refs:
        ids["itemId"].update(i["id"] for i in frame.get("duplicates",[]))
    new = {c["as"] for c in commands if c["type"]=="createItem" and "as" in c}
    fresh_actions = {f"{c['as']}:{i}" for c in commands if c["type"]=="decompose" and "as" in c
                     for i,_ in enumerate(c["payload"].get("actions") or ())}
    fresh_actions.update(c["as"] for c in commands if c["type"]=="createSingleAction" and "as" in c)
    confirm = hint=="mixed" and bool(DISCUSS.search(text) or _DELIBERATE.search(text))
    for command in commands:
        kind,p = command["type"],command["payload"]
        field = EXISTING.get(kind)
        if kind=="schedule" and refs:
            unrelated = set(p.get("actionIds") or ()) - ids["actionId"] - fresh_actions
            if unrelated:
                if hint=="mixed" or KEEP_WORDS.search(text):
                    confirm = True
                else:
                    raise ValueError("mismatched selected target")
        if kind in ("moveUnit","unschedule") and refs:
            # One unit can hold other steps. Editing the entire group on the
            # strength of one selection needs review even if the unit ID matches.
            if any(u["unitId"]==p.get("unitId") and set(u["actionIds"])-ids["actionId"]
                   for groups in frame.get("scheduled",{}).values() for u in groups):
                confirm = True
        if hint=="capture":
            # Capturing a new object can generate steps and schedule them. Never
            # let a similar object from the context become the one being rewritten.
            if field and not (field=="itemId" and p.get(field) in new):
                raise ValueError("capture overwrites existing")
            if kind=="decompose" and p.get("itemId") not in new|ids["itemId"]:
                raise ValueError("capture overwrites existing")
        if not field or (field=="itemId" and p.get(field) in new):
            continue
        if p.get(field) in ids[field]:
            continue
        if kind=="editAction" and not refs and not selected and p.get(field)==frame.get("threadAction"):
            continue
        if refs and not KEEP_WORDS.search(text) and not MIXED.search(text):
            raise ValueError("mismatched selected target")
        if kind in ("unschedule","moveUnit") and not refs and KEEP_WORDS.search(text):
            # Broad rescheduling can mention the exceptions rather than the set.
            # Only accept identifiable groups on a named day for this path.
            if any(day in frame.get("mentionedDays",()) and any(
                    row["unitId"]==p.get("unitId") for row in groups)
                   for day,groups in frame.get("scheduled",{}).items()):
                continue
        confirm = True
    return confirm


def baseline_batch_size(text):
    """A count on an explicitly named batch, never a durable setting or an object selector."""
    compact = unicodedata.normalize("NFKC",text).replace(" ","")
    if "保底" not in compact or re.search("进阶|[不别没无]|假如|如果|能否|是否|除|还是|或者|其中|各自|[?？]",compact):
        return None
    counts = re.findall(r"(?<![\d一二三四五六七八九十])([2-8两二三四五六七八])(?:个|组|件|条|项)",compact)
    if len(counts)!=1 or not re.search(r"(?:全|都|一并|一起|放进|加入|放入|排进|放到|列为|设为).{0,16}保底",compact):
        return None
    return int(counts[0]) if counts[0].isdigit() else ("一二三四五六七八".index(counts[0].replace("两","二"))+1)


def unnamed_copy(frame, text, hint):
    """A singular edit of an identical title is not a unique selector.

    A loose title search can still be useful to ask, never to choose a row. Leave
    explicit references, named parents, batches and relative selectors to the
    normal checks. Return only current, user-visible, pending actions.
    """
    if (hint or frame.get("entry") or frame.get("refs") or len(text)>320
            or not re.search("改|换成|改到|调到|更正|挪到|移到|估时|改名|退回|暂缓|删除",text)
            or re.search(r"全部|每[个项件条]|都|一并|一起|[两二三四五六七八\d]+[个项件条组]|"
                         r"第[一二三四五六七八\d]|最后|最早|最近|刚才|后[面边者]|前[面边者]|"
                         r"除了|其余|之前的|不动|不要|不用|别|没有|能否|假如|如果|举例",text)):
        return []
    candidates = explicit_targets(frame,text)
    if (len(candidates)<2 or len({a["title"] for a in candidates})!=1 or
            not all(a["title"] in text and len(a["title"])>=2 for a in candidates)):
        return []
    if any(a["subject"]!=a["title"] and a["subject"] in text for a in candidates):
        return []
    if len({a["day"] for a in candidates})>1 and len(frame.get("mentionedDays",[]))==1:
        day = frame["mentionedDays"][0]
        if sum(a["day"]==day for a in candidates)==1 and re.search(r"(?:今天|明天|后天|周[一二三四五六日])的",text):
            return []
    return [a["id"] for a in candidates]
