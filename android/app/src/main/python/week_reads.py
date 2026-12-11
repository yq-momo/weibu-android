"""Shared read of plan facts used by the page and model contexts.

This module depends only on the supplied row reader, date and time zone. The
caller owns any SQLite read transaction and chooses the plan window.
"""
import datetime as dt


def read_week(rows, today, tz, *, extended):
    """Return plans, directions and calendar slices for ``today``'s week.

    The page keeps its legacy past and scheduled-future plans. Model contexts
    ask for only the seven-day window beginning at ``today``.
    """
    if not callable(rows):
        raise TypeError("rows must be callable")
    if not isinstance(today, dt.date) or isinstance(today, dt.datetime):
        raise TypeError("today must be a date")

    end = today + dt.timedelta(days=6)
    start, last = today.isoformat(), end.isoformat()
    if extended:
        days = rows(
            "SELECT * FROM day_plans WHERE day BETWEEN ? AND ? "
            "OR (day>? AND EXISTS(SELECT 1 FROM plan_units u "
            "WHERE u.day=day_plans.day AND u.status IN ('scheduled','completed'))) "
            "OR (day<? AND EXISTS(SELECT 1 FROM plan_units u "
            "WHERE u.day=day_plans.day AND u.status='scheduled')) ORDER BY day",
            (start, last, last, start),
        )
    else:
        days = rows(
            "SELECT * FROM day_plans WHERE day BETWEEN ? AND ? ORDER BY day",
            (start, last),
        )

    plans = []
    for plan in days:
        units, baseline, prefix = [], [], True
        for unit in rows(
            "SELECT * FROM plan_units WHERE day=? AND status IN('scheduled','completed') ORDER BY position",
            (plan["day"],),
        ):
            ids = [
                row["action_id"]
                for row in rows(
                    "SELECT action_id FROM plan_unit_actions WHERE unit_id=? "
                    "ORDER BY member_position IS NULL,member_position,action_id",
                    (unit["id"],),
                )
            ]
            units.append({"id": unit["id"], "actionIds": ids})
            prefix = prefix and unit["is_baseline"] == 1
            if prefix:
                baseline.extend(ids)
        plans.append(
            {"date": plan["day"], "units": units, "baselineActionIds": baseline}
        )

    directions = rows(
        "SELECT id,day AS date,intended_outcome AS text,item_id AS itemId "
        "FROM day_directions WHERE status='active' AND day BETWEEN ? AND ?",
        (start, last),
    )

    schedules = []
    events = rows(
        "SELECT * FROM calendar_events WHERE status!='cancelled' "
        "AND julianday(starts_at)<julianday(?) AND julianday(ends_at)>julianday(?)",
        (
            dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min, tz).isoformat(),
            dt.datetime.combine(today, dt.time.min, tz).isoformat(),
        ),
    )
    for event in events:
        start_at, end_at = [
            dt.datetime.fromisoformat(event[key]).astimezone(tz)
            for key in ("starts_at", "ends_at")
        ]
        for offset in range(7):
            day = today + dt.timedelta(days=offset)
            lower = dt.datetime.combine(day, dt.time.min, tz)
            upper = lower + dt.timedelta(days=1)
            if start_at < upper and end_at > lower:
                schedules.append(
                    {
                        "id": event["id"],
                        "date": day.isoformat(),
                        "title": event["title"],
                        "start": max(start_at, lower).strftime("%H:%M"),
                        "end": "24:00" if end_at >= upper else end_at.strftime("%H:%M"),
                    }
                )

    return plans, schedules, directions
