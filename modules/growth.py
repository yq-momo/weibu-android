"""Deterministic projection of plan-day growth from committed facts (RC5).
No new source of truth. The end-of-day effective plan is the settlement basis.
A later completion never backdates a leaf. A reversal invalidates its earlier credit.
Unrecorded days remain absent, not invented zero days. Incomplete tracking is withheld.
"""
import datetime as dt
import json
from collections import defaultdict
from zoneinfo import ZoneInfo

RULE_VERSION = 'r30.1'
SERIES = {
    'bloom': [(1, '一日花开'), (5, '五日芳菲'), (15, '花满枝头'), (40, '繁花似锦'), (7, '七日花期')],
    'action': [(1, '初次破土'), (5, '渐成节奏'), (14, '行有足迹'), (30, '积步成径'), (90, '四时长行')],
    'baseline': [(3, '稳稳扎根'), (10, '根深叶茂'), (25, '深耕不辍'), (60, '根深成荫')],
    'restart': [(1, '重新出发'), (3, '归来有路'), (7, '向前如初')],
}


def evaluate(records, today):
    """Port of the embedded R30.1 achievement rules, not new milestones."""
    hits = {k: [] for k in ('action', 'bloom', 'baseline')}
    seen_action = False
    zero_run, bloom_run, recovery = [], [], None
    previous = None
    awards = {}
    for row in sorted(records, key=lambda r: r['date']):
        day, p, a = row['date'], row['plannedUnits'], row['completedUnits']
        if day > today:
            continue
        date = dt.date.fromisoformat(day)
        if previous is None or (date - previous).days != 1:
            zero_run, bloom_run, recovery = [], [], None
        closed = day < today and row['settled']
        flowering = closed and row['allMet'] and a > 0 and p > 0
        if a > 0:
            hits['action'].append(day)
            if seen_action and len(zero_run) >= 2:
                recovery = {'interruption': zero_run[-2:], 'days': []}
            if recovery is not None:
                recovery['days'].append(day)
            seen_action, zero_run = True, []
        elif closed and p > 0:
            zero_run.append(day)
            recovery = None
        else:
            zero_run = []
            if not (closed and p == 0):
                recovery = None
        if flowering:
            hits['bloom'].append(day)
            bloom_run.append(day)
        else:
            bloom_run = []
        if closed and row['goalMet'] and p > 0 and a > 0:
            hits['baseline'].append(day)
        for kind, levels in SERIES.items():
            for i, (threshold, name) in enumerate(levels, 1):
                streak = kind == 'bloom' and i == 5
                ident = f'{kind}:r30:'+('streak' if streak else str(i))
                dates = bloom_run if streak else (recovery['days'] if recovery else []) if kind == 'restart' else hits[kind]
                if ident in awards or len(dates) < threshold:
                    continue
                if streak:
                    evidence = f'连续 {threshold} 个自然日的有效安排全部完成（特别纪念）。'
                elif kind == 'bloom':
                    evidence = f'累计 {threshold} 个日期的有效安排全部完成。'
                elif kind == 'baseline':
                    evidence = f'累计 {threshold} 个日期完成明确的保底行动。'
                elif kind == 'restart':
                    evidence = f'在一次明确中断后，恢复并累计 {threshold} 个行动日，期间未再出现有计划却零完成的记录。'
                else:
                    evidence = f'累计 {threshold} 个不同日期发生过实际行动。'
                awards[ident] = dict(id=ident, kind=kind, level=i, name=name, date=day,
                    evidence=evidence, evidenceDates=(recovery['interruption'] if kind == 'restart' else [])+dates[:threshold], ruleVersion=RULE_VERSION)
        previous = date
    return sorted(awards.values(), key=lambda x:x['id'])


def project_growth(c, today, timezone, limit=100000, *, detail_end=None):
    """Called within the same read snapshot as the UI projection.

    Reconstruct the historical unit set before local midnight from the append-only
    tracked journal. Membership insertion is separately verified. Current effective
    execution receipts, rather than current action status alone, prove completion.
    The cutoff is exclusive. Later undo is a correction; later redo is not a
    replacement for yesterday's fact. A tracking gap suppresses that date.
    """
    zone = ZoneInfo(timezone)
    today_date = dt.date.fromisoformat(today)
    end_date = dt.date.fromisoformat(detail_end) if detail_end is not None else today_date
    if end_date > today_date or end_date.isoformat() != (today if detail_end is None else detail_end):
        raise ValueError('invalid history range')
    first = max(dt.date.min.toordinal(), end_date.toordinal() - 6)
    first_visible = dt.date.fromordinal(first).isoformat()
    last_visible = end_date.isoformat()
    cutoffs = {}
    def cutoff(day):
        if day not in cutoffs:
            cutoffs[day] = dt.datetime.combine(dt.date.fromisoformat(day)+dt.timedelta(days=1), dt.time.min, zone).astimezone(dt.timezone.utc)
        return cutoffs[day]
    def timestamp(v):
        t = dt.datetime.fromisoformat(v)
        if t.tzinfo is None:
            raise ValueError('naive history timestamp')
        return t.astimezone(dt.timezone.utc)
    def rows(q, args=()):
        return [dict(x) for x in c.execute(q, args)]
    units = rows('SELECT id,day,status,is_baseline FROM plan_units WHERE day<=? ORDER BY day,position,id LIMIT ?', (today,limit+1))
    plan_days = rows('SELECT day FROM day_plans WHERE day<=? ORDER BY day LIMIT ?', (today,limit+1))
    if len(units)>limit or len(plan_days)>limit:
        return [], [], {'complete':False,'reason':'growth_scan_limit'}
    unit_by_id = {u['id']:u for u in units}
    tracked = rows("SELECT object_kind,object_id,mutation,occurred_at,delta_json FROM change_log WHERE object_kind IN ('unit','membership','day') ORDER BY seq LIMIT ?", (limit+1,))
    if len(tracked)>limit:
        return [], [], {'complete':False,'reason':'growth_scan_limit'}
    history = {}
    # When a real goal is reduced, finishing the remaining actions earlier
    # did not by itself earn the seal. A change in the set of required units
    # can be the last fact needed. Position changes and extras never count.
    goal_changes = {}
    def required(state):
        return state.get('is_baseline') == 1 and state.get('status') in ('scheduled','completed')
    memberships = defaultdict(set)
    created_days = set()
    unknown = set()
    for ch in tracked:
        kind, ident = ch['object_kind'], ch['object_id']
        if kind == 'day':
            if ident < today and ch['mutation']=='insert' and timestamp(ch['occurred_at'])<cutoff(ident):
                created_days.add(ident)
            continue
        if kind == 'membership':
            if ch['mutation']!='insert':
                continue
            unit_id, action_id = json.loads(ident)
        else:
            unit_id = ident
        unit = unit_by_id.get(unit_id)
        if unit is None:
            continue
        day = unit['day']
        if timestamp(ch['occurred_at']) >= cutoff(day):
            continue
        if kind=='membership':
            memberships[unit_id].add(action_id)
        elif ch['mutation']=='insert' or unit_id in history:
            state = history.setdefault(unit_id,{})
            before = required(state)
            state.update(json.loads(ch['delta_json'])['after'])
            if before != required(state):
                goal_changes[day] = timestamp(ch['occurred_at'])
        elif day < today:
            unknown.add(day)
    # Existing rows with no tracked creation are not proof of a past plan.
    for u in units:
        if u['day']<today and u['id'] not in history:
            # A later insert (e.g. undo replacement) cannot affect the earlier day.
            created = c.execute('SELECT created_at FROM plan_units WHERE id=?',(u['id'],)).fetchone()[0]
            if timestamp(created)<cutoff(u['day']):
                unknown.add(u['day'])
    # Keep display order alongside the membership proof. A group contributes
    # precisely once, regardless of how many individual actions it contains.
    members_now = defaultdict(list)
    for m in rows('SELECT m.unit_id,m.action_id FROM plan_unit_actions m JOIN plan_units u ON u.id=m.unit_id '
                  'WHERE u.day<=? ORDER BY m.unit_id,m.member_position IS NULL,m.member_position,m.action_id LIMIT ?', (today,limit+1)):
        members_now[m['unit_id']].append(m['action_id'])
    if sum(map(len,members_now.values()))>limit:
        return [], [], {'complete':False,'reason':'growth_scan_limit'}
    events = rows("SELECT e.action_id,e.occurred_at FROM execution_events e WHERE e.kind='completed' AND NOT EXISTS(SELECT 1 FROM execution_events r WHERE r.reverses_event_id=e.id) LIMIT ?", (limit+1,))
    if len(events)>limit:
        return [], [], {'complete':False,'reason':'growth_scan_limit'}
    completed_at = defaultdict(list)
    for e in events:
        completed_at[e['action_id']].append(timestamp(e['occurred_at']))
    days = defaultdict(list)
    recent = defaultdict(list)
    proved = defaultdict(list)
    for u in units:
        ident, day = u['id'],u['day']
        state = u if day==today else history.get(ident)
        if not state or state['status'] not in ('scheduled','completed'):
            continue
        members = members_now[ident] if day==today else memberships[ident]
        if not members or (day<today and members!=set(members_now[ident])):
            unknown.add(day)
            continue
        done = state['status']=='completed' and all(any(t<cutoff(day) for t in completed_at[a]) for a in members)
        days[day].append((done,state.get('is_baseline')))
        if done and first_visible <= day <= last_visible:
            entry = {'id': ident, 'actionIds': members_now[ident],
                     'baseline': state.get('is_baseline') == 1}
            # Marking a group complete is the last member's live receipt. Only
            # show a minute on its own local date, never a guessed time of work.
            times = [[t for t in completed_at[a] if t < cutoff(day)] for a in members]
            if all(len(ts) == 1 for ts in times):
                last = max(ts[0] for ts in times).astimezone(zone)
                if last.date().isoformat() == day:
                    entry['markedAt'] = last.strftime('%H:%M')
                    if entry['baseline'] and required(history.get(ident,{})):
                        proved[day].append(last.astimezone(dt.timezone.utc))
            recent[day].append(entry)
    result = []
    for d in plan_days:
        day=d['day']
        if day in unknown or (day<today and day not in created_days):
            unknown.add(day)
            continue
        values=days[day]
        p=len(values);a=sum(done for done,_ in values)
        baseline=[done for done,flag in values if flag==1]
        result.append(dict(date=day,plannedUnits=p,completedUnits=a,goalMet=bool(baseline) and all(baseline),allMet=p>0 and a==p,settled=day<today))
        # Resolve labels against the same visible action snapshot.
        # A retracted, unverified or deleted action must not reappear by title.
        if first_visible <= day <= last_visible:
            result[-1]['completedPlan'] = recent[day]
            if result[-1]['goalMet'] and len(proved[day]) == len(baseline) and day in goal_changes:
                stamp = max(max(proved[day]),goal_changes[day]).astimezone(zone)
                if stamp.date().isoformat() == day:
                    result[-1]['goalAt'] = stamp.strftime('%H:%M')
    # The UI must not merge an unverifiable day into a streak as zero activity.
    return result,evaluate(result,today),{'complete':not unknown,'unknownDates':sorted(unknown),'ruleVersion':RULE_VERSION,'basis':'effective_plan_at_local_midnight_with_reversal_corrections'}

def recorded_week(business, end):
    """Read just one seven-day detail window at a consistent revision.

    Titles stay in the caller's visible action projection. The revision and
    business day must both match before it can pair those titles with IDs.
    """
    c = business.c
    c.execute('BEGIN')
    try:
        app = c.execute('SELECT revision,timezone FROM app_state WHERE id=1').fetchone()
        zone = app['timezone'] or 'Asia/Shanghai'
        today = dt.datetime.now(ZoneInfo(zone)).date().isoformat()
        days, _, coverage = project_growth(c, today, zone, detail_end=end)
        return dict(today=today, revision=app['revision'], end=end,
                    days=[d for d in days if 'completedPlan' in d],
                    reason=coverage.get('reason'))
    finally:
        c.execute('ROLLBACK')
