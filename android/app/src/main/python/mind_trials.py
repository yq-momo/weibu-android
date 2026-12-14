"""Optional, revocable seven-day experiment. Reuse knowledge approvals and existing receipts.

Behavioural evidence can only make a *suggestion*. It cannot start a trial,
change estimates or apply a plan. Only an explicitly approved, unexpired
version of this exact offer enables an additional choice on a day preview.
"""
import datetime as dt
from dataclasses import replace

from mind_planner import Allocation, due_day

RULE = "给单日试排建议时，能留余量就多给一个精简选项。保留保底和到期行动，由我选择，不自动调整。"
REQUEST = "我想试用七天，请暂时记住这条规划偏好。"+RULE


def active(c,stamp):
    # A matching sentence in a note, imported file, chat or inferred rule is
    # not enough. Versioned edits automatically stop the deterministic affordance.
    row = c.execute("""
        SELECT k.id,k.version,k.valid_until FROM personal_knowledge k
        JOIN knowledge_revisions v ON v.knowledge_id=k.id AND v.version=k.version
        JOIN chat_context h ON h.input_id=v.source_input_id
        JOIN ai_jobs j ON j.input_id=h.input_id
        JOIN chat_approvals a ON a.job_id=j.id AND a.status='applied'
        WHERE k.kind='context' AND k.scope='planning' AND k.method_key IS NULL
          AND k.status='active' AND k.certainty='user_confirmed' AND k.version=1 AND k.content=?
          AND json_extract(h.context_json,'$.useDraft.kind')='trial'
          AND (k.valid_from IS NULL OR julianday(k.valid_from)<=julianday(?))
          AND julianday(v.changed_at)<=julianday(?) AND julianday(k.valid_until)>julianday(?)
        ORDER BY v.changed_at DESC LIMIT 1""",(RULE,stamp,stamp,stamp)).fetchone()
    if row:
        return {"id":row[0],"version":row[1],"until":row[2]}


def offer(b,summary,today):
    edits = summary.get("estimateChanges")
    if (not edits or edits["limited"] or edits["shorter"] or edits["trialEligible"]<2
            or b.permissions()["knowledge"]=="deny" or b.permissions()["planning"]=="deny"
            or active(b.c,summary["to"])):
        return
    # Do not nudge again after refusal or silence during this rolling week.
    sent = b.c.execute("""
        SELECT 1 FROM mind_receipts m JOIN ai_jobs j ON j.id=m.job_id
        WHERE julianday(j.updated_at)>=julianday(?) AND json_type(m.body,'$.trial')='object'
        LIMIT 1""",(summary["from"],)).fetchone()
    if not sent:
        return {"draft":REQUEST,"revision":b.rev()+1,"asOf":today,"content":RULE}


def proposal(frame,text):
    if (frame["refs"] or text!=REQUEST or frame["policy"]["knowledge"]=="deny"
            or frame["policy"]["planning"]=="deny" or frame.get("bufferTrial")):
        raise ValueError("changed draft")
    until = dt.datetime.fromisoformat(frame["inputRecordedAt"])+dt.timedelta(days=7)
    return {"commands":[{"type":"setKnowledge","payload":{"kind":"context","scope":"planning",
                "content":RULE,"validUntil":until.isoformat()}}],
            "reason":"只改变试排建议的呈现。自本次提交起七天内有效，可提前停用。",
            "reply":"变更详情见下方。","mandate":text}


def alternative(frame,plan):
    trial = frame.get("bufferTrial")
    if (not trial or not isinstance(plan,Allocation) or plan.timeline or plan.limit is None
            or plan.unknown or plan.minutes>plan.limit or len(plan.picked)<2):
        return
    # Prefix only. Include the last due/urgent step even if it isn't baseline.
    count = max(plan.floor,1)
    for n,a in enumerate(plan.picked,1):
        due = due_day(a.get("due_at"),frame["timeZone"])
        if due is not None and due.isoformat()<=plan.day:
            count = max(count,n)
    if count>=len(plan.picked):
        return
    spent = sum(r["estimated_minutes"] for r in plan.picked[:count])
    if plan.minutes<=spent:
        return
    return {"count":count,"saved":plan.minutes-spent,"free":plan.limit-spent,"trial":trial}


def reduce_preview(frame,old,plan):
    if not old or old!=alternative(frame,plan):
        raise ValueError("changed draft")
    chosen = plan.picked[:old["count"]]
    return replace(plan,picked=chosen,minutes=sum(a["estimated_minutes"] for a in chosen))


def usage(c,start,end):
    # Count only real receipt offers and later verified commands from their own
    # choices. No inference from silence, unrelated edits or similar text.
    offered,applied = c.execute("""
        WITH shown AS (
            SELECT j.id FROM ai_jobs j JOIN mind_receipts r ON j.id=r.job_id
            WHERE j.status='succeeded' AND julianday(j.updated_at) BETWEEN julianday(?) AND julianday(?)
              AND json_type(r.body,'$.suggestion.lighter')='object'
        ), chosen AS (
            SELECT DISTINCT json_extract(h.context_json,'$.useDraft.jobId') source
            FROM ai_jobs j JOIN chat_context h ON h.input_id=j.input_id
            JOIN mind_receipts r ON r.job_id=j.id
            WHERE j.status='succeeded' AND julianday(j.updated_at) BETWEEN julianday(?) AND julianday(?)
              AND json_extract(h.context_json,'$.useDraft.kind')='lighter'
              AND json_extract(r.body,'$.changes[0]')='schedule'
        )
        SELECT COUNT(*),COUNT(chosen.source) FROM shown LEFT JOIN chosen ON source=shown.id
        """,(start,end,start,end)).fetchone()
    if offered:
        return {"offered":offered,"applied":applied}
