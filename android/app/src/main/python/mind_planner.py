"""Bounded planning. Input is an immutable read, output is a suggestion, never a write.

Known minutes are a budget, not a measure of value. Sparse dynamic programming
keeps at most eight groups. No inference of free time from calendar gaps.
"""
import datetime as dt
from dataclasses import dataclass
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Allocation:
    day: str
    picked: tuple
    floor: int
    limit: int | None
    minutes: int
    unknown: int
    outside: int
    delayed: int
    warnings: tuple
    timeline: dict | None = None

    def summary(self):
        detail = f"预计 {self.minutes} 分钟" if self.minutes else ""
        if self.unknown:
            detail += ("，另有 " if detail else "") + f"{self.unknown} 项用时待定"
        if self.limit is not None:
            if self.picked and not self.unknown:
                detail = f"本次可用 {self.limit} 分钟，预计用 {self.minutes} 分钟，还剩 {self.limit-self.minutes} 分钟"
            else:
                detail += ("，" if detail else "") + f"本次可用 {self.limit} 分钟"
        return detail

    def mirrored_by(self, commands):
        """A redundant spelling of *this same* offer. No aliases or additional effects."""
        expected = self.commands()
        if not isinstance(commands,list) or len(commands)!=len(expected):
            return False
        for cmd, canonical in zip(commands,expected):
            if (not isinstance(cmd,dict) or set(cmd)!={"type","payload"} or
                    cmd["type"]!="schedule" or not isinstance(cmd["payload"],dict)):
                return False
            payload = cmd["payload"]
            # An omitted flag inherits the displayed offer. An explicit flag must
            # be a real boolean matching the same prefix, never int(0/1).
            if "baseline" in payload and type(payload["baseline"]) is not bool:
                return False
            if {"baseline":canonical["payload"]["baseline"],**payload}!=canonical["payload"]:
                return False
        return True

    def commands(self):
        return [{"type":"schedule", "payload":{"day":self.day, "actionIds":[a["id"]],
                                              "baseline":i < self.floor}}
                for i,a in enumerate(self.picked)]


def due_day(value, zone):
    if value is None:
        return None
    if len(value) == 10:
        return dt.date.fromisoformat(value)
    at = dt.datetime.fromisoformat(value)
    return (at.astimezone(ZoneInfo(zone)) if at.tzinfo else at).date()


def day_view(frame, day):
    current = frame["current"]
    facts = next((x for x in current["planningFacts"]["dailyFacts"] if x["day"] == day), None)
    if facts is None:
        raise ValueError("day outside planning window")
    plan = next((x for x in current["plans"] if x["date"] == day), {})
    floor_ids = set(plan.get("baselineActionIds", ()))
    units = plan.get("units", ())
    floor = sum(bool(x["actionIds"]) and x["actionIds"][0] in floor_ids for x in units)
    return facts, len(units), floor


def _best(candidates, slots, minutes):
    """Lexicographic urgency, then useful work, then the smaller time cost.

    One state per cardinality and cost. The loop reads only earlier candidates,
    so no action can be taken twice. A dominated higher-cost state cannot help
    the remaining choices. Stable input order breaks ties reproducibly.
    """
    if not slots or not candidates:
        return ()
    if minutes is None:
        return tuple(a for a, _ in candidates[:slots])
    zero = (0,0,0,0)
    bins = [{0:(zero, ())}] + [{} for _ in range(slots)]
    for index, (a, utility) in enumerate(candidates):
        cost = a["estimated_minutes"]
        if cost is None or cost > minutes:
            continue
        for n in range(min(index, slots-1), -1, -1):
            dest = bins[n+1]
            for used, (score, chosen) in bins[n].items():
                next_cost = used + cost
                if next_cost > minutes:
                    continue
                gain = tuple(x+y for x,y in zip(score,utility))
                if next_cost not in dest or gain > dest[next_cost][0]:
                    dest[next_cost] = (gain, chosen + (index,))
            best = None
            for k in sorted(dest):
                if best is not None and dest[k][0] <= best:
                    del dest[k]
                else:
                    best = dest[k][0]
    _, _, indices = max((score, -cost, chosen) for layer in bins
                        for cost,(score,chosen) in layer.items())
    return tuple(candidates[i][0] for i in indices)


@dataclass(frozen=True)
class Room:
    slots: int
    minutes: int | None
    used: int
    prefix: int
    goal: int | None
    warnings: tuple

    def new_baseline(self):
        return max(0,(1 if self.goal is None else self.goal)-self.prefix) if self.used==self.prefix else 0


def free_room(frame, day, *, available=None, floor=None, light=False, max_new=None,
              additional=False, targeted=False, in_window=False):
    """One source of truth for the single-day and joint allocators."""
    facts, used, prefix = day_view(frame, day)
    current = frame["current"]
    if day < frame["today"]:
        raise ValueError("past date")
    cutoff = facts["configuredCapacityMinutes"]
    spare = max(0, cutoff - facts["plannedKnownMinutes"]) if cutoff is not None else None
    if available is not None:
        # A spoken remaining-day budget includes unfinished work, not completed
        # estimates. An explicit "another N minutes" already excludes it.
        remaining = available if additional else max(0,available-facts["remainingKnownMinutes"])
        spare = min(spare, remaining) if spare is not None else remaining
    if floor is None:
        floor = frame.get("floors", {}).get(day)
    warnings = []
    free_slots = max(0, 8 - used)
    if not free_slots:
        warnings.append("这一天的 8 组行动已排满")
    if (cutoff is not None or (available is not None and not additional)) and facts["remainingUnknownCount"]:
        warnings.append(f"原计划还有 {facts['remainingUnknownCount']} 项用时待定，暂不追加")
        free_slots = 0
    if available is not None and not additional and facts["remainingKnownMinutes"]:
        warnings.append(f"未完成安排已占预计 {facts['remainingKnownMinutes']} 分钟")
    if cutoff is not None and facts["plannedKnownMinutes"] > cutoff:
        warnings.append(f"已排的估时超过当天容量 {facts['plannedKnownMinutes'] - cutoff} 分钟")
    if floor is not None and floor > prefix and used != prefix:
        warnings.append("已有进阶行动，调整保底线后才能继续扩大保底")
    if not in_window and facts["calendarIncludingTentativeMinutes"]:
        warnings.append(f"日程另占 {facts['calendarIncludingTentativeMinutes']:g} 分钟")
    if current["candidates"]["truncated"]["ready"]:
        warnings.append("待排清单较长，只比较了当前候选")
    effort = current["settings"].get("intensity") or "balanced"
    target = {"relaxed":1, "balanced":3, "ambitious":5}.get(effort,3)
    # Capacity is a ceiling. Keep the user’s chosen intensity even when time is ample.
    if light or (spare is None and facts["calendarIncludingTentativeMinutes"] >= 360):
        target = 1
    if not targeted and (max_new is None or light):
        free_slots = min(free_slots, max(0, max(floor or 0, target) - used))
        if free_slots == 0 and used < 8:
            warnings.append("已有安排，先留一点余量")
    if max_new is not None:
        free_slots = min(free_slots, max_new)
    return Room(free_slots,spare,used,prefix,floor,tuple(warnings))


def excluded_ids(frame,day):
    limit = frame.get("excluded",{})
    return set(limit.get("*",())) | set(limit.get(day,()))


def allocate(frame, day, *, only=None, available=None, floor=None, priority=(), light=False,
             max_new=None, excluded=(), additional=False, window=None):
    """Respect the existing prefix, partial work, all-day budget and the *remaining* budget.

    The UI's explicit goal outranks an automatic target. A requested zero
    is meaningful. Never disturb a unit to make a new baseline fit.
    """
    if window:
        if window.day!=day or additional:
            raise ValueError("window mismatch")
        available = min(available,window.total) if available is not None else window.total
    room = free_room(frame,day,available=available,floor=floor,light=light,max_new=max_new,
                     additional=additional,targeted=only is not None,in_window=bool(window))
    current = frame["current"]
    dated = dt.date.fromisoformat(day)
    free_slots, spare, warnings = room.slots, room.minutes, list(room.warnings)
    candidates = current["candidates"]["ready"]
    if only is not None:
        candidates = [a for a in candidates if a["id"] in only]
    excluded = set(excluded) | excluded_ids(frame,day)
    candidates = [a for a in candidates if a["id"] not in excluded]
    held = frame.get("setAside",{}).get(day,())
    if held:
        skipped = [a for a in candidates if a["id"] in held]
        if skipped:
            names = "、".join(a["title"][:20] for a in skipped[:2])
            risk = any((d:=due_day(a["due_at"],frame["timeZone"])) and d<=dated for a in skipped)
            warnings.append(f"从这天退回的 {len(skipped)} 项先不重排（{names}）"+("，其中有到期行动" if risk else ""))
            candidates = [a for a in candidates if a["id"] not in held]
    preferred = {k:len(priority)-i for i,k in enumerate(priority)}
    ranked = []
    unknown = late = 0
    for a in candidates:
        due = due_day(a["due_at"], frame["timeZone"])
        days = (due-dated).days if due else None
        if days is not None and days < 0 and day > frame["today"]:
            late += 1
            continue
        if a["estimated_minutes"] is None and spare is not None:
            unknown += 1
            continue
        urgent = days is not None and days <= 0
        soon = days is not None and days <= 2
        # A model recommendation is a tiebreaker, not permission to ignore deadlines.
        value = (int(urgent), int(soon), 1 + preferred.get(a["id"],0),
                 max(0, 31-days) if days is not None else 0)
        order = (days if days is not None else 10**6, -preferred.get(a["id"],0),
                 a["estimated_minutes"] is None, a["title"], a["id"])
        ranked.append((order,a,value))
    ranked.sort(key=lambda x:x[0])
    possible = [(a,v) for _,a,v in ranked]
    if spare is None and only is None:
        # Preserve urgency while admitting at most one unestimated piece of work.
        first_unknown = next((a["id"] for a,_ in possible if a["estimated_minutes"] is None), None)
        possible = [(a,v) for a,v in possible if a["estimated_minutes"] is not None or a["id"] == first_unknown]
    timeline = None
    if window:
        chosen,timeline,notices = window.pack(possible,free_slots,spare)
        warnings = notices+warnings
    else:
        chosen = _best(possible, free_slots, spare)
    if late:
        warnings.append(f"{late} 项会错过截止，未往后排")
    if unknown:
        warnings.append(f"{unknown} 项未估时，仍留在待安排")
    if spare is not None and not chosen and possible and free_slots:
        need = min(a["estimated_minutes"] for a,_ in possible)
        if need>spare:
            warnings.append(f"最短也要 {need} 分钟，比可用时间多 {need-spare} 分钟")
    floor = room.goal if room.goal is not None else 1
    base = min(len(chosen),room.new_baseline())
    if room.prefix + base < floor and chosen and room.used==room.prefix:
        warnings.append(f"保底目标是 {floor} 组，目前能排 {room.prefix+base} 组")
    return Allocation(day, chosen, base, spare, sum(a["estimated_minutes"] or 0 for a in chosen),
                      sum(a["estimated_minutes"] is None for a in chosen),
                      len(candidates)-len(chosen), late, tuple(warnings),timeline)
