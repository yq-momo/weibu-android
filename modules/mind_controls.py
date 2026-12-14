"""User-owned daily targets and assistant preferences. No model-facing writes."""
import datetime as dt
from hashlib import sha256

import mind_trials
import mind_relief
import mind_reference
from business import check_fields
from service import Conflict, dump, now, required_text

DEFAULTS = {"effort":"adaptive", "voice":"natural"}


def install(c):
    # Additive runtime tables. The reviewed, distributable empty seed stays byte-identical.
    c.execute("""CREATE TABLE IF NOT EXISTS mind_days(
        day TEXT PRIMARY KEY REFERENCES day_plans(day), floor_count INTEGER NOT NULL
        CHECK(floor_count BETWEEN 0 AND 8))""")
    c.execute("""CREATE TABLE IF NOT EXISTS mind_preferences(
        id INTEGER PRIMARY KEY CHECK(id=1), effort TEXT NOT NULL, voice TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS mind_receipts(
        job_id TEXT PRIMARY KEY REFERENCES ai_jobs(id), body TEXT NOT NULL CHECK(json_valid(body)))""")


def installed(c):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mind_days'").fetchone() is not None


def preferences(c):
    row = c.execute("SELECT effort,voice FROM mind_preferences WHERE id=1").fetchone()
    return {"effort":row[0], "voice":row[1]} if row else dict(DEFAULTS)


def targets(c, today):
    return {k:v for k,v in c.execute(
        "SELECT day,floor_count FROM mind_days WHERE day BETWEEN ? AND date(?, '+6 day')", (today,today))}


def _days(b,today):
    return b.rows("""
        SELECT p.day, p.capacity_minutes AS capacityMinutes, d.floor_count AS floorCount
        FROM day_plans p LEFT JOIN mind_days d ON d.day=p.day
        WHERE p.day BETWEEN ? AND date(?, '+6 day')
          AND (d.floor_count IS NOT NULL OR p.capacity_minutes IS NOT NULL) ORDER BY p.day""",(today,today))


def controls(b, today):
    # Legacy clients and old read-only copies can still project without migrating anything.
    if not installed(b.c):
        return {}
    data = {"assistant":preferences(b.c), "days":_days(b,today)}
    if views := mind_relief.pressure(b,today,data["days"]):
        data["pressure"] = views
    trial = mind_trials.active(b.c,now())
    if trial:
        data["trial"] = trial
    return data


def desired_floor(c, day):
    if installed(c):
        row = c.execute("SELECT floor_count FROM mind_days WHERE day=?", (day,)).fetchone()
        if row is not None:
            return row[0]
    return None


def baseline_for_append(b, day, requested, live):
    """Never move the user's prefix. A saved goal can also precede the first action."""
    goal = desired_floor(b.c, day)
    if goal is None:
        return requested
    expected = len(live) < goal and all(u["is_baseline"] for u in live)
    if b.actor == "ai" and expected != requested:
        raise ValueError("invalid floor")
    return expected


def check_order(b, day, n, live):
    goal = desired_floor(b.c, day)
    current = sum(u["is_baseline"] for u in live)
    # Dragging between two slots does not change a saved, partly filled goal.
    if goal is None or n == current:
        return
    if b.actor == "ai":
        if n != min(goal, len(live)):
            raise ValueError("invalid floor")
        return
    # The explicit goal preview in the planner replaces the previous setting.
    b.c.execute("UPDATE mind_days SET floor_count=? WHERE day=?", (n, day))


def _set_day(b, value, stamp, version):
    check_fields(value, ["day","capacityMinutes","floorCount"])
    day, capacity, floor = value["day"], value["capacityMinutes"], value["floorCount"]
    date = dt.date.fromisoformat(required_text(day))
    if date.isoformat() != day or not 0 <= (date - dt.date.fromisoformat(b.today())).days <= 6:
        raise Conflict("日期已变化，请重新打开这一天。")
    for x, top in ((floor,8),(capacity,1440)):
        if x is not None and not (type(x) is int and 0 <= x <= top):
            raise ValueError("invalid day target")
    live = b.live(day)
    original = b.c.execute("SELECT capacity_minutes,baseline_minutes FROM day_plans WHERE day=?", (day,)).fetchone()
    if original and original[1] is not None and capacity is not None and original[1] > capacity:
        raise Conflict("已有保底分钟数超过这个时间，请先核对原计划。")
    before = {"day":day, "capacityMinutes":original[0] if original else None,
              "floorCount":desired_floor(b.c, day)}
    if (floor is not None and floor != before["floorCount"]
            and min(floor,len(live)) != sum(u["is_baseline"] for u in live)):
        # Match the direct order editor. Preserve absolute positions, including holes
        # left by returned units. Only the prefix changes.
        n = min(floor,len(live))
        for index,u in enumerate(live):
            if u["is_baseline"] == int(index < n):
                continue
            if u["status"] != "scheduled" or any(
                    m["status"] != "pending" for m in b.unit(u["id"])["members"]):
                raise Conflict("已经开始的行动不能跨过保底线，请保留它的位置。")
            b.c.execute("UPDATE plan_units SET is_baseline=? WHERE id=?", (int(index<n),u["id"]))
    if original is None:
        b.c.execute("""INSERT INTO day_plans(day,precision,updated_at) VALUES(?,?,?)""",
                    (day, "detailed" if (date-dt.date.fromisoformat(b.today())).days < 3 else "rough", stamp))
    if original is None or original[0] != capacity:
        b.c.execute("UPDATE day_plans SET capacity_minutes=?,capacity_basis=? WHERE day=?",
                    (capacity,"user" if capacity is not None else None,day))
    if floor is None:
        b.c.execute("DELETE FROM mind_days WHERE day=?", (day,))
    else:
        b.c.execute("""INSERT INTO mind_days VALUES(?,?)
                     ON CONFLICT(day) DO UPDATE SET floor_count=excluded.floor_count""", (day,floor))
    b.touch(day,stamp)
    b.audit("setDayGoal",stamp,version,[{"type":"day","id":day}],before,value)


def _quick_task(b, value, stamp, version):
    """A literal, user-authored to-do. No chat, intent inference or model job.

    The owner, action and optional placement share the caller's transaction
    and operation receipt. A failed placement must not leave a hidden task.
    """
    check_fields(value, ["title","day"], ["minutes","note","completionCriterion","dueAt"])
    title = required_text(value["title"]).strip()
    day = value["day"]
    if day is not None and day!=b.today():
        raise Conflict("今天的日期已变，请重新打开。")
    if day and len(b.live(day))>=8:
        raise Conflict("今天已经排满 8 组，可以先存到待安排。")
    if any(field in value and not isinstance(value[field],str) for field in ("note","completionCriterion")):
        raise ValueError("invalid task text")
    estimate = value.get("minutes")
    if estimate is not None and (type(estimate) is not int or not 1<=estimate<=9007199254740991):
        raise ValueError("invalid estimate")
    task = {k:value[k] for k in ("minutes","note","completionCriterion","dueAt") if k in value}
    task.update(title=title)
    action = b._direct("createSingleAction",task,stamp,version)
    if day:
        b._direct("schedule",dict(day=day,actionIds=[action["actionId"]]),stamp,version)


def save(b, request):
    """Authenticated, idempotent manual control. A stale sheet cannot replace a newer goal."""
    check_fields(request, ["opId","expectedRevision","kind","value"])
    kind, values = request["kind"], request["value"]
    op, expected = required_text(request["opId"]), request["expectedRevision"]
    if len(op) > 200 or type(expected) is not int or kind not in ("assistant","day","reduceDay","useEstimate","quickTask"):
        raise ValueError("invalid controls")
    fingerprint = sha256(dump(["mind",kind,values,expected]).encode()).hexdigest()
    # Keep a voluntary acceptance distinct from an independently entered estimate.
    command = kind if kind in ("useEstimate","quickTask") else "mindControls"
    with b.operation("user",command,op), b.tx():
        prev = b.c.execute("SELECT request_fingerprint,committed_revision FROM command_receipts WHERE op_id=?",
                           (op,)).fetchone()
        if prev:
            if prev[0] != fingerprint:
                raise Conflict("此操作编号已有其他用途。")
            return {"revision":prev[1],"opId":op,"duplicate":True}
        if b.rev() != expected or b.c.execute("SELECT 1 FROM chat_requests WHERE request_id=?", (op,)).fetchone():
            raise Conflict("计划或设置已更新，请重新查看。")
        stamp = now()
        if kind == "day":
            _set_day(b, values, stamp, expected)
        elif kind=="quickTask":
            _quick_task(b,values,stamp,expected)
        elif kind=="useEstimate":
            mind_reference.use_local(b,values,stamp,expected)
        elif kind=="reduceDay":
            mind_relief.reduce_day(b,values,stamp,expected,_days(b,b.today()))
        else:
            check_fields(values, ["effort","voice"])
            if (values["effort"] not in ("light","adaptive","deep","classic")
                    or values["voice"] not in ("brief","natural","warm","detail")):
                raise ValueError("invalid assistant preferences")
            b.c.execute("""INSERT INTO mind_preferences VALUES(1,?,?)
                ON CONFLICT(id) DO UPDATE SET effort=excluded.effort,voice=excluded.voice""",
                (values["effort"], values["voice"]))
        b.c.execute("UPDATE app_state SET revision=revision+1 WHERE id=1")
        b.c.execute("INSERT INTO command_receipts VALUES(?,?,?,?,?,?,?)",
                    (op,fingerprint,"user","mindControls",expected,expected+1,stamp))
        return {"revision":expected+1,"opId":op}
