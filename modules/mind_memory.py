"""Personal evidence for the current query. No inference grants a durable write."""
import datetime as dt
import re
import unicodedata
from zoneinfo import ZoneInfo

from mind_time import DATE, dates, origin

from service import required_text


def matched_scopes(b, text, refs, stamp, *, methods):
    """Rank exact links first, then literal names. Bound content *after* finding matches.

    A cut on the first N alphabetically ordered domain names drops late exact
    matches. Scan names, never unrelated rule bodies. A match is a candidate.
    """
    linked = {}
    for r in refs:
        if r["type"] not in ("item","action"):
            continue
        item = r["id"] if r["type"]=="item" else b.one("actions",r["id"])["item_id"]
        scope = b.one("items",item)["method_scope"]
        if scope and scope!="all":
            linked[scope] = "linked_item"
    predicate = "method_key IS NOT NULL" if methods else "method_key IS NULL AND scope NOT IN ('planning','intake')"
    rows = b.c.execute(f"""SELECT DISTINCT scope FROM personal_knowledge WHERE {predicate}
        AND scope<>'all' AND status='active' AND (valid_from IS NULL OR julianday(valid_from)<=julianday(?))
        AND (valid_until IS NULL OR julianday(valid_until)>julianday(?))
        ORDER BY length(scope) DESC,scope""",(stamp,stamp))
    hint = text.casefold()
    matches = {}
    for (scope,) in rows:
        if scope and scope not in linked and scope.casefold() in hint:
            matches[scope] = "literal_input"
            if len(matches)>10:
                break
    return {**linked,**matches}


def related_context(b, text, refs, stamp):
    scopes = matched_scopes(b,text,refs,stamp,methods=False)
    if not scopes:
        return []
    names = list(scopes)[:10]
    marks = ",".join("?" for _ in names)
    entries = b.rows(f"""SELECT id,kind,content,scope,certainty,version,valid_until
        FROM personal_knowledge WHERE method_key IS NULL AND scope IN ({marks}) AND status='active'
        AND (valid_from IS NULL OR julianday(valid_from)<=julianday(?))
        AND (valid_until IS NULL OR julianday(valid_until)>julianday(?))
        ORDER BY CASE WHEN certainty='inferred' THEN 1 ELSE 0 END,updated_at DESC,id LIMIT 13""",
        (*names,stamp,stamp))
    if not entries:
        return []
    return {"candidates":[dict(row,match=scopes[row["scope"]]) for row in entries[:12]],
            "more":len(entries)>12 or len(scopes)>10,
            "note":"按关联事项或字面范围召回。仅供核对。不得把推测当成用户的要求，不能跨范围套用。"}


def bind_conditions(data):
    """Present a method alongside the conditions under which it may apply.

    Link by exact active scope only. This moves, rather than copies, existing
    evidence into the same bounded group. Inferences, global rules and other
    domains never become facts. It is up to the model to judge feasibility.
    """
    knowledge = data.get("scopedKnowledge") or {}
    groups = data.get("personalMethods",())
    current = [f for f in knowledge.get("candidates",()) if f["kind"]=="context"
               and f["certainty"] in ("user_confirmed","user_stated") and f["scope"]!="all"]
    if not current or not groups:
        return
    matched = {f["scope"] for f in current} & {g["scope"] for g in groups}
    if not matched:
        return
    data["methodChecks"] = [
        {"scope":g["scope"],"match":g["match"],
         "conditions":[f for f in current if f["scope"]==g["scope"]],
         "usual":g["methods"]}
        for g in groups if g["scope"] in matched]
    visible = {f["id"] for f in current if f["scope"] in matched}
    handled = {m["id"] for group in data["methodChecks"] for m in group["usual"]}
    data["personalMethods"] = [g for g in groups if g["scope"] not in matched]
    other = [x for x in knowledge["candidates"] if x["id"] not in visible]
    if other or knowledge["more"]:
        data["scopedKnowledge"] = dict(knowledge,candidates=other)
    else:
        data.pop("scopedKnowledge",None)
    for item in data.get("linkedProgress",()):
        if item.get("methods"):
            item["methods"] = [m for m in item["methods"] if m["id"] not in handled]


CONDITION_HINT = ("methodChecks 按范围把仍有效的情况 conditions 和惯用方法 usual 放在一起。"
                  "先看用户这次的更新和这项进展，再判断哪种方法现在做得到。"
                  "若必要条件不具备，直接从现有资源可做的一步开始，别先建议一件办不到的事。"
                  "没有冲突才沿用该方法。只对真正用上的方法填 methodRefs。"
                  "暂时受阻不表示方法已改变，过期也不能证明条件已恢复。")


_NO_MEMORY = re.compile(
    r"(?:别|不要|不用|不要再|不必|无需|不要帮我|别帮我|不要把|别把)(?:把|将)?[^。！？,，\n]{0,13}"
    r"(?:记住|记为|记成|存成|存为|(?:当[作成]|更新|记录|写入|保存|改变|改动|修改)[^。！？,，\n]{0,8}"
    r"(?:偏好|习惯|规律|长期|方法|个人认知|记忆|知识))"
)
_SINGLE_USE = re.compile(
    r"(?:这次|这一次|这回|这一回|本次|今天|眼下)[^。，,！？!?；;\n]{0,14}"
    r"(?:别|不|先不|不要|无需|暂不)(?:再)?(?:按照|按|用|遵循|套用|照|沿用|依照|使用|参考|执行)"
    r"(?!(?:再)?(?:改|更|动|调整|修|替换|停用|取消|保存|记|新建|确认))"
    r"[^。，,！？!?；;\n]{0,14}(?:方法|老办法|惯例|习惯)")
_WINDOW = re.compile(
    r"(?:只|仅)(?:限于?|在|记住?到?|对|到)?(今天|今日|这周|本周|本月|这个月)"
    r"|(今天|今日|这周|本周|本月|这个月)(?:结束|过后|一过|过完)(?:就|即)?(?:失效|过期|不用再记)")
_SHORT_TERM = re.compile(r"(?:只|仅)(?:限|在|记|记到|对)?(?:这次|这一次|这几天|本次)|临时记|暂时记|有效期|记到(?=\d|明|下|周)|限到|失效")
_CLOCK = re.compile(r"(?P<date>"+DATE.pattern+r")(?:T|的)?(?P<hour>\d{1,2}):(?P<minute>\d{2})(?!\d|:)")


def one_time_exception(surface):
    """A one-off opt-out does not retire or revise a stored method."""
    return bool(_SINGLE_USE.search(surface) and not re.search(
        "另(?:请|外)|今后|以后|长期改|永久|请停用|请替换|换用|改用",surface))


def _ceiling(text,frame):
    """Only hard upper limits, anchored at the original local input time.

    A date on a task or a clock mentioned in passing is not an expiry.
    We never invent an expiry for a model proposal that omitted one.
    """
    start = origin(frame)
    window = _WINDOW.search(text)
    if window:
        term = window[1] or window[2]
        day = start.date()
        if "周" in term:
            day += dt.timedelta(days=7-day.weekday())
        elif "月" in term:
            day = (day.replace(day=28)+dt.timedelta(days=4)).replace(day=1)
        else:
            day += dt.timedelta(days=1)
        yield dt.datetime.combine(day,dt.time(),start.tzinfo)
    for m in _CLOCK.finditer(text):
        if (re.search(r"(?:仅限|截止|有效|只记|记住|记|保留|限)到(?:上海时间|北京时间)?$",text[:m.start()])
                or re.match(r"(?:一到|后|起)?(?:就|即|自动)?(?:失效|过期|忘掉|不再有效)",text[m.end():])):
            day = dt.date.fromisoformat(dates(m["date"],frame)[0][1])
            zone = ZoneInfo("Asia/Shanghai") if text[:m.start()].endswith(("上海时间","北京时间")) else start.tzinfo
            yield dt.datetime.combine(day,dt.time(int(m["hour"]),int(m["minute"])),zone)


def check_request(payload, text, frame):
    """Conservative hard stops. The existing policy still requires explicit confirmation."""
    text = unicodedata.normalize("NFKC",text).replace(" ","")
    if _NO_MEMORY.search(text):
        raise ValueError("memory declined")
    expiry = payload.get("validUntil")
    if not expiry and (_SHORT_TERM.search(text) or _WINDOW.search(text)):
        raise ValueError("temporary only")
    if expiry is not None:
        try:
            end = dt.datetime.fromisoformat(required_text(expiry))
            if (end.tzinfo is None or end<=dt.datetime.fromisoformat(frame["asOfStamp"]) or
                    any(end>ceiling for ceiling in _ceiling(text,frame))):
                raise ValueError("invalid expiry")
        except (TypeError,ValueError,OverflowError):
            raise ValueError("invalid expiry") from None


def card(k):
    return {"id":k["id"],"kind":"knowledge","title":k["content"],"scope":k["scope"],
            "source":k["certainty"],"version":k["version"],"state":k["status"],
            "method":bool(k["method_key"]),"validUntil":k["valid_until"]}


def record_methods(b, commands):
    # Use the version that passed validation. A later command in the same batch
    # may already have replaced the active row. No model-supplied title here.
    used = []
    keys = dict.fromkeys((m["id"],m["version"]) for c in commands if c["type"]=="decompose"
                         for m in c["payload"].get("methodRefs",()))
    if keys:
        import json
        for ident,version in list(keys)[:8]:
            current = b.one("personal_knowledge",ident)
            if current["version"]!=version:
                old = b.c.execute("SELECT after_json FROM knowledge_revisions WHERE knowledge_id=? AND version=?",
                                  (ident,version)).fetchone()
                if not old:
                    continue
                current = json.loads(old[0])
            used.append(card(current))
    return used
