"""From an input to its saved estimate and later edits, in operation order.

Bounded reconstruction from existing records. Never infer who predicted a
number from who saved it, or elapsed time from a correction.
"""
from collections import Counter, defaultdict

from mind_time import stated_availability, stated_estimate


def _summary(events, entry, supplied, title_changed):
    """Include round trips, clears, mixed channels and histories without an entry.

    A before-value on an edit is local evidence, even if creation was earlier.
    It must never be described as the first saved value or as a user request.
    """
    if not events:
        return
    # First and last are absolute here only if we actually saw the creation.
    if (len(events)==1 and entry and entry[2]=="对话" and events[0][2]=="手动"
            and all(type(n) is int for n in events[0][:2])):
        return  # Net adjustments already have a separate card.
    row = {"edits":len(events)}
    if entry:
        title,initial,via = entry
        row.update(atEntry=title[:80],initial=initial,entryVia=via)
        if supplied is not None:
            row["requested"] = supplied
        if title_changed:
            row["descriptionChanged"] = True
        if initial==events[-1][1] and any(after!=initial for _,after,_ in events[:-1]):
            row["restored"] = True
    # Keep each pair explicit. Even a gap must not look like a continuous series.
    row["changes"] = [{"before":a,"after":b,"via":via} for a,b,via in events[-5:]]
    return row


def estimate_evidence(c,start,end,*,request=""):
    """Only single-action, short, original messages inside this window are eligible.

    A limited history may hide a second action from the same input. Do not
    attribute numbers to a user when the provenance could be incomplete.
    """
    changes = c.execute("""
        WITH recent AS (
            SELECT seq,object_id,actor,command,mutation,operation_ref,
                   json_extract(delta_json,'$.before.estimated_minutes') prior,
                   json_extract(delta_json,'$.after.estimated_minutes') minutes,
                   json_extract(delta_json,'$.after.title') title,
                   json_type(delta_json,'$.after.estimated_minutes') IS NOT NULL AS timed,
                   (json_type(delta_json,'$.after.title') IS NOT NULL OR
                    json_type(delta_json,'$.after.completion_criterion') IS NOT NULL) AS rewritten
            FROM change_log
            WHERE object_kind='action'
              AND julianday(occurred_at) BETWEEN julianday(:start) AND julianday(:end)
              AND (timed OR rewritten)
            ORDER BY seq DESC LIMIT 401)
        SELECT c.object_id,c.actor,c.command,c.mutation,c.minutes,c.title,c.timed,c.rewritten,
               c.operation_ref,r.text,c.prior
        FROM recent c
        LEFT JOIN ai_jobs j ON j.id=c.operation_ref AND j.status='succeeded'
             AND c.actor='ai' AND c.command='chatApply' AND c.mutation='insert'
        LEFT JOIN chat_context h ON h.input_id=j.input_id
             AND json_type(h.context_json,'$.material') IS NULL
             AND json_type(h.context_json,'$.useDraft') IS NULL
        LEFT JOIN raw_inputs r ON r.id=h.input_id AND length(r.text)<=500
             AND julianday(r.recorded_at) BETWEEN julianday(:start) AND julianday(:end)
        ORDER BY c.seq DESC""",dict(start=start,end=end)).fetchall()
    limited = len(changes)>400
    inserts = Counter(r[8] for r in changes if r[3]=="insert")
    # An action ID, never the title, ties an edit to its input. Process latest
    # active records first, but reconstruct each action in monotone seq order.
    by_action = defaultdict(list)
    for record in changes[:400]:
        by_action[record[0]].append(record)
    pairs,errors,histories,spoken = [],[],[],[]
    matched = literal = eligible = 0
    for records in by_action.values():
        entry = supplied = available = None
        edited = False
        events = []
        for _,actor,op,mutation,value,title,timed,rewritten,job,text,prior in reversed(records):
            via = "对话" if actor=="ai" and op=="chatApply" else "手动" if actor=="user" else "其他"
            if mutation=="insert" and title:
                entry = title,value,via
                if via=="对话" and text and not limited and inserts[job]==1:
                    supplied = stated_estimate(text)
                    if request and title in request:
                        available = stated_availability(text)
            elif mutation=="update":
                edited |= bool(rewritten)
                if timed:
                    if via=="手动" and op!="editAction":
                        via = "采用参考" if op=="useEstimate" else "其他"
                    events.append((prior,value,via))
        if row:=_summary(events,entry,supplied,edited):
            histories.append(row)
        if not entry or entry[2]!="对话":
            continue
        title,value,_ = entry
        final = events[-1][1] if events else value
        if available is not None:
            spoken.append({"title":title[:80],"available":available,"explicitEstimate":supplied,
                           "recorded":value,"last":final})
        if supplied is not None and supplied!=value:
            errors.append({"title":title[:80],"requested":supplied,"recorded":value,"last":final})
        # A clear, a non-manual change, or no net change cannot trigger a
        # trial. A correction to a wrong initial transcription cannot either.
        if (type(value) is not int or value<=0 or not events or value==final or
                any(via!="手动" or type(after) is not int or after<=0 for _,after,via in events)):
            continue
        matched += int(edited)
        literal += int(supplied==value)
        eligible += int(not edited and final>value and supplied in (None,value))
        pairs.append({"atEntry":title[:80],"original":value,"adjusted":final})
    edits = audit = history = None
    if pairs:
        longer = sum(p["adjusted"]>p["original"] for p in pairs)
        edits = {"longer":longer,"shorter":len(pairs)-longer,"withOtherEdits":matched,
                 "trialEligible":eligible,"limited":limited,"examples":pairs[:3]}
    if literal or errors:
        audit = {"different":len(errors),"nowMatches":sum(e["last"]==e["requested"] for e in errors),
                 "matchesBeforeManual":literal,"examples":errors[:3]}
    if histories:
        history = {"count":len(histories),"restored":sum(bool(h.get("restored")) for h in histories),
                   "examples":histories[:3],"limited":limited}
    return edits,audit,history,spoken[:3]


ESTIMATE_HINT = ("estimateAudit 只核对这七天中一条消息录入一个行动、原话明确标注的预计用时。"
                 "matchesBeforeManual 项是你报的数字与录入相同，你后来手动改了，不能当成我估少或估多。"
                 "different 项原话和当时录入不同，其中 nowMatches 项后来已一致。"
                 "样例按分钟列出原话 requested、当时存下 recorded、窗口末的 last，空表示没填。"
                 "若相关，优先说明具体差异和后来的结果。我可以核对录入，不推测你为什么改，不把估时当成实耗。")

HISTORY_HINT = ("estimateHistory 补充净变化看不出的改动，可能与其他统计重叠。"
                "采用参考表示用户选择了历史估时，无法当作独立手填。"
                "同一行动按操作顺序列分钟，restored 指改后回到录入值。initial 为初次录入，缺失表示本周内未查到录入，"
                "不可把修改前的数字当作最初的要求。requested 仅来自明确口述。每项最多列最后五次修改，空表示未填。")
