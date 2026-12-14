"""Look up a small, comparable set of previous manual estimates for the current action.

This is a local reference, not a learned duration or a new preference. Use
existing committed journal entries and the current snapshot, never chat text,
tap intervals or values that came through a model/offer acceptance.
"""
import datetime as dt
import re
import unicodedata
from zoneinfo import ZoneInfo

from business import check_fields
from read_snapshot import ReadWindow, read_snapshot
from service import Conflict, now, required_text


HINT = ("referenceEstimate 是当前未估时行动的参考。只核对近90个本地日期，已完成、事项与行动描述相同，"
        "用户在编辑页改过且沿用至今的估时。values 从近到远，每天最多一条，最多五个编辑日。"
        "这是预估分钟，无法证明实际用时。只在用户问建议时给建议。hint 只是有至少三天相近记录时的中间样本。"
        "记录少时说清样本有限，差距大时说明范围并问本次工作量。空列表只表示没查到符合这些条件的手填估时。")


def question(text):
    """An opt-in read about similar work. Decline quotes and other time windows."""
    s = re.sub(r"\s+","",unicodedata.normalize("NFKC",text))
    if (not s or len(s)>180 or re.search(r"""["“”‘’「」『』'《》]""",s)
            or not re.search("同样|一样的|类似|同类|同一类|同名|这种|这类|相同|同款",s)
            or not re.search("之前|往常|过去|历史|上次|以前|以往|平时|原来|曾经|最近|近90天|通常|一般",s)
            or not re.search("估时|预计|估计|耗时|用时|时长|多久|分钟|多长时间",s)
            or not re.search(r"\?|几|多[久长少]|哪些|什么|建议|参考|核对|查[下查一]|看[看下]",s)):
        return False
    # No broadening a veto or a narrower period into the default 90 days.
    if re.search(r"(?:不(?:要|用|必|需)?|别|无需|禁止|勿).{0,10}(?:参考|看|查|用以前|按以前|历史|以往|过去|之前|同类|往常|同样)|"
                 r"(?:以前|过去|以往|历史|旧的?).{0,8}(?:不用|别看|不看|忽略|不参考|别参考)|"
                 r"只(?:看|说|问|查|核对).{0,5}(?:这次|本次|当前|现在)|"
                 r"改成|改为|设成|填上|加上|设为|替我填|帮我填|排[进到入]|安排[到在]|新建|添加|删除|另[外加]",s):
        return False
    window = re.sub(r"(?<!\d)90天(?:最多最近[五5]天)?","",s)
    return not re.search(r"今[天日]|昨[天日]|前天|[上下去今本]个?[周月年]|星期|[一二三四五六七八九十两\d]+个?[天日周月年次号]|"
                         r"\d[./-]\d|最近一次|仅上次|只看上次",window)


def _samples(c,ref,frame):
    zone = ZoneInfo(frame["timeZone"])
    start_day = dt.date.fromisoformat(frame["today"])-dt.timedelta(days=89)
    start = dt.datetime.combine(start_day,dt.time(),tzinfo=zone).isoformat()
    # A match today is insufficient if the definition of this work changed
    # after the edit. Same-content rewrites that return to the old value also
    # stay out. Current names and notes are compared in SQLite, never exported.
    rows = c.execute("""
        SELECT c.occurred_at,a.estimated_minutes
        FROM actions t JOIN items p ON p.id=t.item_id
        JOIN actions a ON a.title=t.title AND a.status='completed'
          AND a.note IS t.note AND a.completion_criterion IS t.completion_criterion
          AND a.prerequisites IS t.prerequisites AND a.stage_id IS t.stage_id
        JOIN items i ON i.id=a.item_id AND i.status!='deleted' AND i.title=p.title
          AND i.method_scope IS p.method_scope AND i.outcome IS p.outcome AND i.details_json IS p.details_json
        JOIN change_log c ON c.object_kind='action' AND c.object_id=a.id
        WHERE t.id=? AND c.actor='user' AND c.command='editAction' AND c.mutation='update'
          AND julianday(c.occurred_at) BETWEEN julianday(?) AND julianday(?)
          AND a.estimated_minutes>0 AND json_extract(c.delta_json,'$.after.estimated_minutes')=a.estimated_minutes
          AND json_extract(c.delta_json,'$.before.estimated_minutes') IS NOT a.estimated_minutes
          AND NOT EXISTS (SELECT 1 FROM change_log x
              WHERE x.object_kind='action' AND x.object_id=a.id AND x.seq>c.seq
                AND (json_type(x.delta_json,'$.after.estimated_minutes') IS NOT NULL OR
                     json_type(x.delta_json,'$.after.title') IS NOT NULL OR
                     json_type(x.delta_json,'$.after.note') IS NOT NULL OR
                     json_type(x.delta_json,'$.after.completion_criterion') IS NOT NULL OR
                     json_type(x.delta_json,'$.after.item_id') IS NOT NULL OR
                     json_type(x.delta_json,'$.after.prerequisites') IS NOT NULL OR
                     json_type(x.delta_json,'$.after.stage_id') IS NOT NULL))
          AND NOT EXISTS (SELECT 1 FROM change_log y
              WHERE y.object_kind='item' AND y.object_id=i.id AND y.seq>c.seq
                AND (json_type(y.delta_json,'$.after.title') IS NOT NULL OR
                     json_type(y.delta_json,'$.after.outcome') IS NOT NULL OR
                     json_type(y.delta_json,'$.after.details_json') IS NOT NULL OR
                     json_type(y.delta_json,'$.after.method_scope') IS NOT NULL))
        ORDER BY julianday(c.occurred_at) DESC,c.seq DESC""",(ref,start,frame["asOfStamp"]))
    per_day,represented = {},0
    low = high = None
    for stamp,value in rows:
        day = dt.datetime.fromisoformat(stamp).astimezone(zone).date().isoformat()
        if day not in per_day and len(per_day)==5:
            break
        per_day.setdefault(day,value)
        low = min(low,value) if low is not None else value
        high = max(high,value) if high is not None else value
        represented += 1
    return per_day,represented,(low,high)


def consensus(samples,bounds=None):
    """One vote per editing day. Any divergent value can veto a shortcut.

    Measure the range against the shortest comparable estimate. A high
    median must not relax the limit just because large entries dominate.
    This is a conservative product choice, not a probability.
    """
    if len(samples)>=3:
        ordered = sorted(samples)
        low,high = bounds or (ordered[0],ordered[-1])
        if high-low<=(low+3)//4:
            return ordered[len(ordered)//2]


def lookup(b,frame,text,draft):
    if (frame["entry"] or frame.get("fromMaterial") or len(frame["refs"])!=1
            or frame["refs"][0]["type"]!="action"):
        return
    ident = frame["refs"][0]["id"]
    last = frame["last"].get("referenceEstimate",{})
    # Re-read the evidence for the exact last offer too. This alone never
    # authorises an edit. A tap must still match the server-side receipt.
    if draft:
        if not (last.get("draft")==text and last["actionId"]==ident):
            return
    elif not question(text):
        return
    return _facts(b,ident,frame)


def _facts(b,ident,frame):
    target = b.c.execute("""SELECT a.title FROM actions a JOIN items i ON i.id=a.item_id
        WHERE a.id=? AND a.status='pending' AND i.status='active' AND a.estimated_minutes IS NULL""",
        (ident,)).fetchone()
    if target:
        by_day,items,bounds = _samples(b.c,ident,frame)
        values = list(by_day.values())
        data = dict(title=target[0],actionId=ident,dates=list(by_day),values=values,hint=consensus(values,bounds))
        if items>len(values):
            data.update(matchedActions=items,editingDays=len(values))
            if bounds!=(min(values),max(values)):
                data.update(rangeMinutes=list(bounds))
        return data


def _local(b,ident,day,stamp):
    """A detail affordance is quieter than an explicit request in chat.

    An intentional clear or any previous estimate on the new action makes
    this shortcut ineligible. Never nudge the user to reverse a decision.
    """
    window = ReadWindow.capture(b.c,stamp)
    if window.today!=day:
        raise Conflict("日期已变，请重新打开待办。")
    if b.c.execute("""SELECT 1 FROM change_log WHERE object_kind='action' AND object_id=?
            AND mutation='update' AND json_type(delta_json,'$.after.estimated_minutes') IS NOT NULL
            LIMIT 1""",(ident,)).fetchone():
        return
    ref = _facts(b,ident,dict(today=day,timeZone=window.zone,asOfStamp=stamp))
    if ref and ref["hint"]:
        return dict(minutes=ref["hint"],values=ref["values"])


def detail(b,request):
    """Local UI only. No free-text query, old titles, timestamps, chat or writes."""
    check_fields(request,["actionId","day","expectedRevision"])
    ident,day = required_text(request["actionId"]),required_text(request["day"])
    revision = request["expectedRevision"]
    with read_snapshot(b.c):
        if type(revision) is not int or revision!=b.rev():
            raise Conflict("待办有更新，请重新查看。")
        return _local(b,ident,day,now())


def use_local(b,values,stamp,version):
    """Called inside the idempotent user transaction. Only edit this one field."""
    check_fields(values,["actionId","day","minutes"])
    ident = required_text(values["actionId"])
    offer = _local(b,ident,required_text(values["day"]),stamp)
    if not offer or type(values["minutes"]) is not int or offer["minutes"]!=values["minutes"]:
        raise Conflict("估时参考已变，请重新查看。")
    b._direct("editAction",dict(actionId=ident,minutes=offer["minutes"]),stamp,version)


def projection(ref):
    """Export no raw history, identifiers, dates, notes or prior instructions."""
    data = dict(title=ref["title"][:120],values=ref["values"],hint=ref["hint"])
    if "matchedActions" in ref:
        data["coverage"] = (f"有{ref['matchedActions']}条不同待办，估时集中在{ref['editingDays']}个编辑日。"
                            "同日合并，只列每天最后一条的分钟数。")
        if interval:=ref.get("rangeMinutes"):
            data["coverage"] += f"包含同日其他记录时，完整估时范围是{interval[0]}至{interval[1]}分钟。"
    return data


def receipt(frame,text):
    ref = frame["referenceEstimate"]
    data = {**ref,"asOf":frame["today"],"revision":frame["revision"]+1}
    policy = frame["policy"]["actions"]
    if (ref["hint"] and policy!="deny" and re.search("合适|比较好|建议|考虑|该留|应该|可以先|留多少|留多久",text)
            and not re.search("只(?:帮我)?(?:看|核对|查|列)|不要建议|不需要建议|不[给做]建议|别建议|不要按钮|别给选项",text)):
        data.update(confirm=policy=="confirm",draft=f"把引用的这项估时改为 {ref['hint']} 分钟。")
    return data


def adopt(frame,offer):
    ref = frame.get("referenceEstimate")
    if (not ref or not ref["hint"] or frame["policy"]["actions"]=="deny" or
            frame["refs"]!=[{"type":"action","id":ref["actionId"]}] or
            any(offer.get(k)!=v for k,v in ref.items())):
        raise ValueError("changed estimate reference")
    return {"type":"editAction","payload":{"actionId":ref["actionId"],"minutes":ref["hint"]}}
