"""Outcomes of choices from actual day-plan cards, as of the question.

Do not infer intent from similar words, add credit for a new plan of the same
action, or turn activation or a checkmark into satisfaction. A placement is one
action on one accepted card. This projection creates no tracking table.
"""
import datetime as dt
from zoneinfo import ZoneInfo


# Join the exact queue job, the old offer, an applied schedule and its immutable
# creation record. A move can carry only the unfinished members into the new
# unit. Follow only such edges for this same action. The end of the selection
# window can be earlier than the time through which we follow its results.
_QUERY = """
WITH RECURSIVE placements AS (
    SELECT j.id job,j.updated_at chosen,c.object_id root,c.seq seq,m.action_id action,u.day original_day,
           substr(json_extract(card.value,'$.title'),1,80) title
    FROM change_log c
    JOIN ai_jobs j ON j.id=c.operation_ref AND j.status='succeeded'
    JOIN chat_context h ON h.input_id=j.input_id
    JOIN mind_receipts r ON r.job_id=j.id
    JOIN mind_receipts offer ON offer.job_id=json_extract(h.context_json,'$.useDraft.jobId')
    JOIN plan_units u ON u.id=c.object_id
    JOIN plan_unit_actions m ON m.unit_id=u.id
    JOIN json_each(r.body,'$.cards') card ON json_extract(card.value,'$.id')=m.action_id
    WHERE c.actor='ai' AND c.command='chatApply' AND c.object_kind='unit' AND c.mutation='insert'
      AND json_extract(h.context_json,'$.useDraft.kind') IN ('suggestion','first','lighter')
      AND json_type(offer.body,'$.suggestion')='object'
      AND json_extract(r.body,'$.changes[0]')='schedule'
      AND julianday(j.updated_at) BETWEEN julianday(:start) AND julianday(:through)
      AND julianday(j.updated_at)<=julianday(:asof)
    ORDER BY c.seq DESC,m.member_position
    LIMIT 121
), chain(root,action,unit,day,hops,moves) AS (
    SELECT root,action,root,original_day,0,0 FROM placements
    UNION ALL
    -- Undoing a completed unit creates an explicit successor on the same
    -- day. Follow that link without counting the undo as a reschedule.
    SELECT a.root,a.action,t.src_id,next.day,a.hops+1,a.moves+(a.day<>next.day)
    FROM chain a
    JOIN trace_edges t ON t.dst_kind='unit' AND t.dst_id=a.unit
        AND t.relation='result_of' AND t.src_kind='unit'
    JOIN plan_unit_actions m ON m.unit_id=t.src_id AND m.action_id=a.action
    JOIN plan_units next ON next.id=t.src_id
    WHERE a.hops<16 AND julianday(next.created_at)<=julianday(:asof)
), final AS (
    SELECT *,row_number() OVER (PARTITION BY root,action ORDER BY hops DESC) AS pos FROM chain
)
SELECT p.job,p.chosen,p.title,p.original_day,u.day,f.hops,f.moves,
       u.status='returned' AND julianday(u.closed_at)<=julianday(:asof) withdrawn,
       EXISTS (
           SELECT 1 FROM execution_events e
           JOIN chain link ON link.root=p.root AND link.action=p.action AND link.unit=e.unit_id
           WHERE e.action_id=p.action AND e.kind='completed'
             AND julianday(e.occurred_at)<=julianday(:asof)
             AND NOT EXISTS (SELECT 1 FROM execution_events r WHERE r.kind='undone'
                             AND r.reverses_event_id=e.id AND julianday(r.occurred_at)<=julianday(:asof))
       ) checked
FROM placements p JOIN final f ON p.root=f.root AND p.action=f.action AND f.pos=1
JOIN plan_units u ON u.id=f.unit
ORDER BY p.seq DESC,p.action
"""


def accepted_plans(c,start,through,*,as_of=None,zone="Asia/Shanghai",latest=False):
    """Within one read snapshot. No projection for unsupported or empty history."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mind_receipts'").fetchone():
        return None
    as_of = as_of or through
    rows = c.execute(_QUERY,{"start":start,"through":through,"asof":as_of}).fetchall()
    if not rows:
        return None
    if latest:
        rows = [r for r in rows if r[0]==rows[0][0]]
        start = through = rows[0][1]
    z = ZoneInfo(zone)
    def local(s):
        return dt.datetime.fromisoformat(s).astimezone(z).isoformat(timespec="minutes")
    report = dict(start=local(start),through=local(through),asOf=local(as_of),
                  selections=len({r[0] for r in rows[:120]}),placements=min(120,len(rows)),
                  checked=0,moved=0,checkedAfterMove=0,withdrawn=0,open=0,
                  limited=len(rows)>120,examples=[])
    examples = []
    for _,_,title,original,last,hops,moves,withdrawn,checked in rows[:120]:
        example = {"title":title,"day":original}
        if moves:
            example.update(moves=moves,lastDay=last)
        if hops==16 and withdrawn:
            report["limited"] = True
            report["unresolved"] = 1+report.get("unresolved",0)
            state = "后续待核对"
        elif moves:
            report["moved"] += 1
            report["checkedAfterMove"] += int(checked)
            state = "改期后有勾选" if checked else ("改期后又退出安排" if withdrawn else "改期后未见有效勾选")
        elif checked:
            report["checked"] += 1
            state = "原安排下有勾选"
        elif withdrawn:
            report["withdrawn"] += 1
            state = "退出原安排"
        else:
            report["open"] += 1
            state = "未见有效勾选"
        examples.append({**example,"state":state})
    # Show a mix of outcomes rather than three similar checks.
    kinds = {}
    for value in examples:
        kinds.setdefault(value["state"],value)
    report["examples"] = examples if len(examples)<=4 else list(kinds.values())[:4]
    return report


HINT = ("acceptedPlans 只统计点选试排且排入成功的行动，按采纳时间筛选，每个排入记录算一次，"
        "按原计划组追踪到 asOf。checked 仍有原安排下的勾选，不一定在计划当天。"
        "moved 指改期，其中 checkedAfterMove 在改期后有有效勾选。withdrawn 离开原安排，"
        "退回后另排不归给这次建议。open 还没看到有效勾选，limited 表示追踪不全。"
        "不能推断完成率、实际用时、满意度、改动原因或永久偏好。")
