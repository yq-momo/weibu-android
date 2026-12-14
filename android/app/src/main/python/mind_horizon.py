"""Compare two or three days together without touching an existing assignment.

The search is exact while its frontier fits. If many combinations survive,
keep a bounded set of promising and low-cost states. Pruning never relaxes
a constraint, and the caller can see whether search coverage was limited.
"""
from dataclasses import dataclass
from datetime import date

from business import check_fields
from mind_planner import Allocation, due_day, excluded_ids, free_room

FRONTIER = 640
MAX_ACTIONS = 48


@dataclass(frozen=True)
class Horizon:
    days: tuple
    warnings: tuple = ()
    limited: bool = False

    @property
    def picked(self):
        return tuple(a for row in self.days for a in row.picked)

    def commands(self):
        return [command for row in self.days for command in row.commands()]

    def mirrored_by(self, commands):
        if len(commands)!=len(self.picked):
            return False
        offset = 0
        for row in self.days:
            end = offset+len(row.picked)
            if not row.mirrored_by(commands[offset:end]):
                return False
            offset = end
        return True

    def summary(self):
        return "。".join(row.day+" "+(row.summary() if row.picked else "未新增") for row in self.days)

    def positions(self):
        return [dict(day=row.day,count=len(row.picked),baseline=row.floor,limit=row.limit)
                for row in self.days]

    def view(self):
        return {"days":[{"day":row.day,"budget":row.summary(),"newBaselineGroups":row.floor,
                         "warnings":list(row.warnings),"steps":[
                             {"id":a["id"],"title":a["title"][:100],"minutes":a["estimated_minutes"],
                              "due":a.get("due_at")} for a in row.picked]} for row in self.days],
                "warnings":list(self.warnings),"limitedSearch":self.limited,
                "usage":"整份采用时 commands=[]，不重复 schedule。回复要说清未排下的到期行动。"}


def _reduce(states, limit):
    # A second set of lighter partial assignments keeps space for later work.
    ranked = sorted(states,key=lambda k:states[k][0],reverse=True)
    top = ranked[:limit*3//4]
    light = sorted(ranked,key=lambda k:sum(k[::2]))[:limit-len(top)]
    keep = dict.fromkeys(top+light+ranked)
    from itertools import islice
    return {k:states[k] for k in islice(keep,limit)}


def _search(rooms, actions, *, frontier=FRONTIER):
    """Key = (minutes, count) per day. Equal keys have exactly the same future options.

    Each action is considered once. Keep commitments due in the window first,
    then earlier deadlines, user targets, named preferences, other feasible
    steps, a small baseline, and finally earlier execution with less time.
    """
    states = {(0,0)*len(rooms):((0,)*8,())}
    limited = False
    for i, (a, eligible, deadline, priority) in enumerate(actions):
        updated = dict(states)
        cost = a["estimated_minutes"]
        for key,(value,chosen) in states.items():
            for j in eligible:
                col = j*2
                load,count = key[col],key[col+1]
                room = rooms[j]
                if count>=room.slots or (room.minutes is not None and load+cost>room.minutes):
                    continue
                floor = count<room.new_baseline()
                new_key = key[:col]+(load+cost,count+1)+key[col+2:]
                score = (value[0]+int(deadline>0),value[1]+deadline,
                         value[2]+int(floor and room.goal is not None),value[3]+priority,
                         value[4]+1,value[5]+int(floor),value[6]-j,value[7]-cost)
                if new_key not in updated or score>updated[new_key][0]:
                    updated[new_key] = (score,chosen+((i,j),))
        if len(updated)>frontier:
            limited = True
            updated = _reduce(updated,frontier)
        states = updated
    return max(states.values(),key=lambda x:x[0]), limited


def coordinate(frame, specs, *, only=None, priority=(), light=False):
    """Plan among ready actions. Missing estimates stay pending. Never fabricate open hours."""
    if not isinstance(specs,list) or not 2<=len(specs)<=3 or type(light) is not bool:
        raise ValueError("two or three days")
    pool = frame["current"]["candidates"]
    ready = {x["id"]:x for x in pool["ready"]}
    for group in (only,priority):
        if group is not None and (not isinstance(group,(tuple,list)) or len(set(group))!=len(group)
                                  or not set(group)<=ready.keys() or len(group)>100):
            raise ValueError("unknown action")
    if only is not None and (not only or not set(priority)<=set(only)):
        raise ValueError("inconsistent selection")
    dates,rooms = [],[]
    warnings = []
    for spec in specs:
        check_fields(spec,["day"],["availableMinutes"])
        day = spec["day"]
        date.fromisoformat(day)
        if dates and day<=dates[-1]:
            raise ValueError("unordered days")
        available = spec.get("availableMinutes")
        if "availableMinutes" in spec and not (type(available) is int and 0<=available<=1440):
            raise ValueError("invalid day limits")
        room = free_room(frame,day,available=available,light=light)
        dates.append(day)
        rooms.append(room)
        if room.minutes is None:
            warnings.append(day+" 未设置可用时间，仅按组数试排")
    if only is not None:
        ready = {i:ready[i] for i in only}
    last = date.fromisoformat(dates[-1])
    preferred = {k:len(priority)-i for i,k in enumerate(priority)}
    actions,unknown,late = [],[],[]
    limits = {day:set(frame.get("setAside",{}).get(day,())) | excluded_ids(frame,day) for day in dates}
    avoided = 0
    for a in ready.values():
        due = due_day(a.get("due_at"),frame["timeZone"])
        if a["estimated_minutes"] is None:
            unknown.append(a)
            continue
        eligible = [j for j,d in enumerate(dates) if due is None or d<=due.isoformat() or d==frame["today"]]
        allowed = [j for j in eligible if a["id"] not in limits.get(dates[j],())]
        if len(allowed)!=len(eligible):
            avoided += 1
        eligible = allowed
        if not eligible:
            if due and due<=last:
                late.append(a)
            continue
        urgency = min(365,(last-due).days+1) if due and due<=last else 0
        rank = (due or date.max,-preferred.get(a["id"],0),a["title"],a["id"])
        actions.append((rank,(a,eligible,urgency,preferred.get(a["id"],0))))
    actions = [entry for _,entry in sorted(actions,key=lambda x:x[0])]
    (_,solution),limited = _search(rooms,actions[:MAX_ACTIONS])
    limited = limited or len(actions)>MAX_ACTIONS or (only is None and pool["truncated"]["ready"])
    used = {i for i,j in solution}
    def names(rows):
        return "、".join(a["title"][:24] for a in rows[:2])+("等" if len(rows)>2 else "")
    if unknown:
        warnings.append(f"{len(unknown)} 项待估时，未加入本次安排（{names(unknown)}）")
    if avoided:
        warnings.append(f"{avoided} 项在试排时避开了本轮排除或原先退回的日期")
    at_risk = late+[a for i,(a,_,deadline,_) in enumerate(actions) if deadline and i not in used]
    if at_risk:
        warnings.insert(0,f"{len(at_risk)} 项在这段时间内到期或已逾期，未排下（{names(at_risk)}）")
    if limited:
        warnings.append("组合较多，只比较了部分可行安排")
    days = []
    for j,(day,room) in enumerate(zip(dates,rooms)):
        items = tuple(actions[i][0] for i,k in solution if k==j)
        base = min(room.new_baseline(),len(items))
        notes = list(room.warnings)
        if room.goal is not None and room.prefix+base<room.goal:
            notes.append(f"距离保底目标还差 {room.goal-room.prefix-base} 组")
        if notes:
            warnings.append(day+" "+ "，".join(notes))
        days.append(Allocation(day,items,base,room.minutes,sum(a["estimated_minutes"] for a in items),
                               0,len(ready)-len(solution),len(late),tuple(notes)))
    return Horizon(tuple(days),tuple(warnings),limited)


def horizon_tool():
    string = {"type":"string"}
    ids = {"type":"array","items":string}
    return {"type":"function","function":{"name":"preview_days",
        "description":("只读，联合试排相互独立的待安排行动。选近七天内的二至三个日期，按日期递增，"
                       "给出唯一 planId。只有用户明确说明该日剩余总量时才填 availableMinutes，不把行动估时当容量。"
                       "only 限定行动 ID，priority 表示同等约束下的偏好顺序。未知估时不排。不会移动原有安排。"),
        "parameters":{"type":"object","additionalProperties":False,"required":["days"],
            "properties":{"days":{"type":"array","minItems":2,"maxItems":3,
                "items":{"type":"object","additionalProperties":False,"required":["day"],
                         "properties":{"day":string,"availableMinutes":{"type":"integer"}}}},
                "only":ids,"priority":ids,"light":{"type":"boolean"}}}}}


def from_receipt(groups, actions):
    """Recover the exact day mapping shown to the user. Never re-optimize an accepted offer."""
    offset = 0
    days = []
    for row in groups:
        end = offset+row["count"]
        part = tuple(actions[offset:end])
        if len(part)!=row["count"] or not 0<=row["baseline"]<=len(part):
            raise ValueError("invalid prior suggestion")
        days.append(Allocation(row["day"],part,row["baseline"],row["limit"],
                               sum(a["estimated_minutes"] or 0 for a in part),
                               sum(a["estimated_minutes"] is None for a in part),0,0,()))
        offset = end
    if len(actions)!=offset or len({a["id"] for a in actions})!=offset:
        raise ValueError("invalid prior suggestion")
    return Horizon(tuple(days))
