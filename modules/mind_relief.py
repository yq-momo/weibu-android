"""Fit existing work into a smaller day. Advisory only; no authority to release units.

One plan unit is indivisible. There are at most eight per day. Enumerating subsets
is cheaper and easier to audit than maintaining a separate optimization dependency.
"""
from collections import defaultdict
import datetime as dt

from mind_planner import due_day


def scheduled_groups(b, start, *, full_titles=False):
    """Use the same snapshot as planning_facts. Include completed members to detect partials."""
    rows = b.rows("""
        SELECT u.id AS unit_id,u.day,u.protection,u.is_baseline,u.position,
               a.id,a.title,a.estimated_minutes,a.status,i.due_at
        FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id
        JOIN actions a ON a.id=m.action_id JOIN items i ON i.id=a.item_id
        WHERE u.day BETWEEN ? AND date(?, '+6 day') AND u.status='scheduled'
        ORDER BY u.day,u.position,m.member_position""",(start,start))
    days = defaultdict(dict)
    for a in rows:
        u = days[a["day"]].setdefault(a["unit_id"],{
            "unitId":a["unit_id"],"position":a["position"],"protection":a["protection"],
            "baseline":bool(a["is_baseline"]),"started":False,
            "minutes":0,"unknown":0,"due":[],"actionIds":[],"titles":[]})
        if a["status"]!="pending":
            u["started"] = True
            continue
        u["actionIds"].append(a["id"])
        u["titles"].append(a["title"] if full_titles else a["title"][:100])
        if a["estimated_minutes"] is None:
            u["unknown"] += 1
        else:
            u["minutes"] += a["estimated_minutes"]
        if a["due_at"]:
            u["due"].append(a["due_at"])
    return {day:list(groups.values()) for day,groups in days.items()}


def _visible(u):
    return {"unitId":u["unitId"],"actionIds":u["actionIds"][:8],"actions":u["titles"][:8],
            "count":len(u["actionIds"]),"knownMinutes":u["minutes"],"unknown":u["unknown"],
            "baseline":u["baseline"]}


def _due(g,zone,date):
    return min(((due_day(d,zone)-date).days for d in g["due"]),default=10**6)


def _movable(g):
    return not (g["started"] or g["protection"]=="core")


def _choices(groups,date,zone,short):
    """Ordered minimal sets. No proper subset also covers this shortfall.

    At most eight groups. The first result after excluding any specifically
    retained groups is the same as re-solving with those groups fixed.
    """
    if len(groups)>8 or short<=0:
        return []
    movable = [g for g in groups if _movable(g)]
    due = [_due(g,zone,date) for g in movable]
    options = []
    for mask in range(1,1<<len(movable)):
        indices = [n for n in range(len(movable)) if mask & (1<<n)]
        spare = sum(movable[n]["minutes"] for n in indices)
        if spare<short or any(spare-movable[n]["minutes"]>=short for n in indices):
            continue
        cost = (sum(due[n]<=0 for n in indices),
                sum(movable[n]["baseline"] for n in indices),
                sum(due[n]<=2 for n in indices),
                sum(movable[n]["protection"]=="normal" for n in indices),
                len(indices),spare,-mask)
        options.append((cost,[movable[n] for n in indices]))
    return sorted(options,key=lambda pair:pair[0])


def fit(groups, day, zone, minutes):
    """Prefer retaining due work, then the baseline, near deadlines and less flexible groups.

    Minimize interruption before filling leftover minutes. A locked or unknown
    member cannot be used to claim a feasible result. Never split a group.
    """
    if type(minutes) is not int or not 0<=minutes<=1440 or len(groups)>8:
        raise ValueError("invalid day limits")
    date = dt.date.fromisoformat(day)
    unknown = sum(g["unknown"] for g in groups)
    fixed = [g for g in groups if g["started"] or g["protection"]=="core"]
    locked = sum(g["minutes"] for g in fixed)
    total = sum(g["minutes"] for g in groups)
    data = {"day":day,"remainingBudget":minutes,"knownOutstanding":total,"fixedMinutes":locked,
            "unknown":unknown,"shortByAtLeast":max(0,total-minutes)}
    if unknown:
        data.update(status="unknown",needEstimate=[_visible(g) for g in groups if g["unknown"]],
                    note="剩余工作有未估时行动，先核对估时，不能断言能放下。")
        return data
    if locked>minutes:
        data.update(status="blocked",unavoidableShortfall=locked-minutes,protected=[_visible(g) for g in fixed],
                    note="即使移走所有可调整的组也放不下。保留已开始或受保护的组，先协商，别批量撤回。")
        return data
    if total<=minutes:
        return {**data,"status":"fits","free":minutes-total}
    cost,returning = _choices(groups,date,zone,total-minutes)[0]
    data.update(status="suggestion",returnWhole=[_visible(g) for g in returning],
                keepKnownMinutes=total-cost[5],releaseMinutes=cost[5],
                affectsDueToday=bool(cost[0]),affectsBaseline=bool(cost[1]),
                note="只是一种保留原顺序的减量方案。退回待安排不会删除行动。用户点名要保留的内容优先。")
    return data


def alternatives(frame, day, available=None, *, additional=False):
    """Give the model a counterfactual. Never classify an unlabelled duration as consent."""
    current = frame["current"]
    facts = next((r for r in current["planningFacts"]["dailyFacts"] if r["day"]==day),None)
    groups = frame.get("scheduled",{}).get(day,())
    if not groups or facts is None:
        return None
    cap = facts["configuredCapacityMinutes"]
    budget = []
    if cap is not None:
        budget.append(max(0,cap-(facts["plannedKnownMinutes"]-facts["remainingKnownMinutes"])))
    if available is not None and not additional:
        budget.append(available)
    if not budget:
        return None
    result = fit(groups,day,frame["timeZone"],min(budget))
    if result["status"]=="fits":
        return None
    if cap is not None and facts["plannedKnownMinutes"]-facts["remainingKnownMinutes"]>cap:
        result["completedEstimateAlreadyAboveCapacity"] = True
    return result


def pressure(b,today,settings):
    """A read-only preview available without configuring a chat provider.

    Use the day's actual saved cap after calendar commitments. A completed
    estimate still occupies its share of that cap, without implying elapsed
    time. Don't propose a guaranteed fit from incomplete estimates.
    """
    caps = {d["day"]:d["capacityMinutes"] for d in settings if d["capacityMinutes"] is not None}
    if not caps or b.permissions()["planning"]=="deny":
        return {}
    zone = b.c.execute("SELECT timezone FROM app_state WHERE id=1").fetchone()[0] or "Asia/Shanghai"
    # Same per-day, distinct-action accounting as planning_facts; no calendar
    # query, extra AI calls or a full projection per day.
    totals = b.rows("""
        SELECT day, SUM(minutes) minutes, COUNT(*)-COUNT(minutes) missing
        FROM (SELECT DISTINCT u.day,a.id,a.estimated_minutes minutes
              FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id
              JOIN actions a ON a.id=m.action_id
              WHERE u.day BETWEEN ? AND date(?, '+6 day')
                AND u.status IN ('scheduled','completed') AND a.status!='deleted')
        GROUP BY day""",(today,today))
    views = {}
    schedule = None
    for row in totals:
        day = row["day"]
        if day not in caps or row["missing"] or row["minutes"]<=caps[day]:
            continue
        if schedule is None:
            schedule = scheduled_groups(b,today,full_titles=True)
        groups = schedule.get(day,())
        if not groups or any(g["unknown"] or not g["titles"] or len(g["titles"])>8 for g in groups):
            continue
        date = dt.date.fromisoformat(day)
        excess = row["minutes"]-caps[day]
        variants = _choices(groups,date,zone,excess)
        if not variants:
            continue
        views[day] = {"asOf":today,"day":day,"capacity":caps[day],"planned":row["minutes"],"over":excess,
            "groups":[dict(id=g["unitId"],titles=g["titles"],minutes=g["minutes"],baseline=g["baseline"],
                           position=g["position"],fixed=not _movable(g),due=_due(g,zone,date)<=0)
                      for g in groups],
            "choices":[[g["unitId"] for g in back] for _,back in variants]}
    return views


def reduce_day(b,requested,stamp,version,settings):
    """Apply exactly what a manual confirmation showed, under the write lock.

    Never accept client-supplied minutes, day limits, ordering or arbitrary
    unit IDs. The manual control is not offered as a tool to the model.
    """
    from business import check_fields
    from service import Conflict,dump
    check_fields(requested,["asOf","day","pin","returnUnits"])
    day,today = requested["day"],b.today()
    view = pressure(b,today,settings).get(day)
    if not view or requested["asOf"]!=today:
        raise Conflict("日期或计划有变化，请重新查看。")
    pins = requested["pin"]
    if (not isinstance(pins,list) or len(pins)>8 or any(not isinstance(i,str) for i in pins)
            or len(pins)!=len(set(pins)) or not set(pins)<={g["id"] for g in view["groups"] if not g["fixed"]}):
        raise ValueError("bad retained groups")
    # Pins may only be added by retaining one of the currently proposed
    # returns. This avoids recording fabricated preferences for unrelated work.
    kept = set()
    chosen = view["choices"][0]
    for pin in pins:
        if pin not in chosen:
            raise ValueError("invalid pin order")
        kept.add(pin)
        chosen = next((v for v in view["choices"] if kept.isdisjoint(v)),[])
    if not chosen or chosen!=requested["returnUnits"]:
        raise Conflict("这份建议已经不适用，请重新查看。")
    for ident in chosen:
        b._direct("unschedule",{"unitId":ident},stamp,version)
    # Reuse the graph. Pins are evidence, returned units are affected objects.
    # change_log already owns the actual deltas. Do not record duplicate titles.
    changed = [{"type":"day","id":day}]+[{"type":"unit","id":i} for i in chosen]
    decision = b.audit("reduceDay",stamp,version,changed,None,None)
    b.c.execute("UPDATE decision_log SET evidence_json=? WHERE id=?",
                (dump([{"type":"unit","id":i} for i in pins]),decision))


def returned_from(b,today,ready):
    """A same-day scheduling hint, never a user trait or a ban on rescheduling.

    Match an actual unschedule decision at that revision. A move, deletion,
    completion undo, newer placement or homonym must not serve as a signal.
    A just-reopened slot otherwise immediately refills with the same action.
    """
    if not ready:
        return []
    import json
    return b.rows("""
        SELECT m.action_id id,u.day,c.actor
        FROM plan_units u JOIN plan_unit_actions m ON m.unit_id=u.id
        JOIN change_log c ON c.object_kind='unit' AND c.object_id=u.id
                 AND json_extract(c.delta_json,'$.after.status')='returned'
        JOIN decision_log d ON d.applied_revision=c.committed_revision
                 AND d.kind='direct_operation' AND d.summary='unschedule' AND d.status='applied'
                 AND json_extract(d.affected_json,'$[0].type')='unit'
                 AND json_extract(d.affected_json,'$[0].id')=u.id
        WHERE u.status='returned' AND u.day BETWEEN ? AND date(?, '+6 day')
          AND m.action_id IN (SELECT value FROM json_each(?))
          AND NOT EXISTS(SELECT 1 FROM plan_unit_actions n JOIN plan_units later ON later.id=n.unit_id
                         WHERE n.action_id=m.action_id AND later.rowid>u.rowid)
        ORDER BY c.seq DESC,m.member_position""",
        (today,today,json.dumps([a["id"] for a in ready])))


def choice_counts(c,start,end):
    """Count actual manual confirmations. No vote is inferred from a dismissed preview."""
    count,changed,groups = c.execute("""
        SELECT count(*),sum(json_array_length(evidence_json)>0),sum(json_array_length(affected_json)-1)
        FROM decision_log WHERE kind='direct_operation' AND actor='user'
          AND summary='reduceDay' AND status='applied'
          AND julianday(created_at) BETWEEN julianday(?) AND julianday(?)""",(start,end)).fetchone()
    if count:
        return {"applied":count,"adjusted":changed,"returned":groups}
