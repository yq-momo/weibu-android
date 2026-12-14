function actionContext(a, items, stages) {
  const item = items.find(
      (x) => String(x.id) === String(a.itemId ?? a.item_id ?? a.taskId ?? a.task_id),
    ),
    stage = stages.find(
      (x) =>
        String(x.id) === String(a.stageId ?? a.stage_id) &&
        String(x.itemId ?? x.item_id) === String(item?.id),
    );
  return {
    groupTitle: a.standalone ? '' : item?.title ?? '',
    itemDue: a.standalone ? null : item?.due_at ?? item?.dueAt ?? null,
    progress: item?.progress ?? '',
    stageTitle: stage?.title ?? stage?.outcome ?? '',
    stageDue: stage?.dueAt ?? null,
    stageTarget: stage?.target_date ?? stage?.targetDate ?? null,
    actionDue: a.actionDueAt ?? null,
    location: typeof a.location === 'string' ? a.location : '',
    essential: Array.isArray(a.essentialConditions)
      ? a.essentialConditions.filter((x) => typeof x === 'string' && x.trim())
      : [],
    priority: a.priority === 'high' ? '优先' : a.priority === 'urgent' ? '紧急' : '',
    prerequisites: typeof a.prerequisites === 'string' ? a.prerequisites : '',
  };
}
function projectBusiness(payload) {
  const raw = payload?.state ?? payload;
  const arr = (x, name) => {
    if (!Array.isArray(x)) throw Error('缺少 ' + name + ' 数据');
    return x;
  };
  if (raw?.revision == null) throw Error('缺少数据版本');
  const items = arr(raw.tasks ?? raw.items, 'tasks'),
    actions = arr(raw.actions, 'actions'),
    plans = arr(raw.plans ?? raw.dayPlans ?? raw.day_plans, 'plans'),
    dirs = arr(raw.directions ?? raw.dayDirections ?? raw.day_directions ?? [], 'directions');
  const day =
    raw.today ??
    raw.serverDate ??
    raw.server_date ??
    raw.asOf ??
    raw.as_of ??
    new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Shanghai',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(new Date());
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) throw Error('业务日期无效');
  const aid = (a) => String(a.id ?? a.actionId ?? a.action_id ?? ''),
    tid = (a) => a.standalone ? '' : String(a.taskId ?? a.task_id ?? a.itemId ?? a.item_id ?? ''),
    title = (a) => String(a.title ?? a.text ?? a.name ?? '未命名事项'),
    dateOf = (p) => p.date ?? p.day ?? p.planDate ?? p.plan_date,
    done = (a) => ['done', 'completed'].includes(String(a.status).toLowerCase()),
    groupMap = new Map(items.map((t) => [String(t.id), { id: String(t.id), title: title(t) }])),
    all = new Map(actions.map((a) => [aid(a), a])),
    editableItems = new Set(items.filter(t=>['active','suspended'].includes(t.status)).map(t=>String(t.id)));
  const byDay = {}, orders = {},
    seen = new Set();
  let baselineCount = 0;
  const add = (date, n) => {
    const d = new Date(date + 'T12:00:00Z');
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  };
  const convert = (a, unit = null) => ({
    id: aid(a),
    title: title(a),
    criterion: String(a.completionCriterion ?? a.completion_criterion ?? ''),
    min:
      Number.isInteger(a.minutes ?? a.estimate?.high) && Number(a.minutes ?? a.estimate?.high) > 0
        ? Number(a.minutes ?? a.estimate?.high)
        : null,
    done: done(a),
    readOnly: a.status != null && a.status !== 'pending',
    unit: unit ?? a.unitId ?? a.unit_id ?? null,
    groupId: tid(a),
    standalone: a.standalone === true,
    progressTarget: raw.mind && editableItems.has(tid(a)) ? tid(a) : null,
    note: String(a.note ?? a.notes ?? ''),
    ...actionContext(a, items, Array.isArray(raw.stages) ? raw.stages : []),
  });
  for (const p of plans) {
    const d = dateOf(p);
    if (!d) continue;
    const us = p.units ?? p.planUnits ?? [],
      ids =
        p.actionIds ??
        p.action_ids ??
        us.flatMap((u) => u.actionIds ?? u.action_ids ?? u.actions ?? []);
    const unitMap = new Map();
    for (const u of us) {
      const id = u.id ?? u.unitId ?? u.unit_id;
      if (id != null)
        for (const a of u.actionIds ?? u.action_ids ?? u.actions ?? [])
          unitMap.set(typeof a === 'object' ? aid(a) : String(a), String(id));
    }
    for (const value of ids) {
      const id = typeof value === 'object' ? aid(value) : String(value),
        a = all.get(id);
      if (!a) continue;
      const list = byDay[d] ?? (byDay[d] = []);
      if (!list.some((t) => t.id === id)) list.push(convert(a, unitMap.get(id)));
      if (d >= day) seen.add(id);
    }
    const baseline = p.baseline_action_ids ?? p.baselineActionIds;
    const rows = byDay[d] || [];
    if (Array.isArray(baseline) && baseline.every((id, i) => String(id) === rows[i]?.id)) {
      if (d === day) baselineCount = baseline.length;
      // Only offer a write for a complete server order. Never infer protection
      // or derive the baseline boundary from an edited list of rows.
      const order = projectOrder(us, rows, baseline.length);
      if (order) orders[d] = order;
    }
  }
  const future = {};
  for (const [d, ts] of Object.entries(byDay)) {
    let offset = Math.round((new Date(d + 'T12:00:00Z') - new Date(day + 'T12:00:00Z')) / 86400000);
    future[offset] = ts;
  }
  const authoritativeReady = Array.isArray(raw.readyActionIds)
    ? new Set(raw.readyActionIds.map(String))
    : null;
  const pool = actions
    .filter((a) =>
      authoritativeReady
        ? authoritativeReady.has(aid(a))
        : ['pending', 'active', 'in_progress', 'partial'].includes(
            String(a.status ?? 'pending').toLowerCase(),
          ) &&
          !seen.has(aid(a)) &&
          !['deleted', 'completed', 'suspended'].includes(
            String(items.find((t) => String(t.id) === tid(a))?.status ?? 'active').toLowerCase(),
          ),
    )
    .map((a) => convert(a));
  for (const o of raw.overdueActions ?? []) {
    const a = all.get(String(o.id));
    if (a && !pool.some((t) => t.id === String(o.id)))
      pool.push({ ...convert(a), overdueDay: o.originalDay, refType: 'action' });
  }
  // Keep a path back to work that predates the current plan. Dates only
  // come from verified membership. Undated completed actions stay undated.
  const completedBySubject = new Map();
  for (const a of actions) if (done(a) && tid(a) && groupMap.has(tid(a))) {
    const id = tid(a);
    if (!completedBySubject.has(id)) completedBySubject.set(id,[]);
    completedBySubject.get(id).push({
      id:aid(a), title:title(a), groupId:id, groupTitle:groupMap.get(id).title, done:true,
    });
  }
  const pendingSubject = (item,decision) => ({
    id:String(item.id), title:title(item), refType:'group', pendingItem:true,
    progress:item.progress, progressTarget:raw.mind && editableItems.has(String(item.id)) ? String(item.id) : null,
    outcome:item.outcome || '', itemDue:item.dueAt ?? item.due_at,
    holdReason:item.hold_reason ?? item.holdReason ?? '', paused:!decision,
    decisionState:decision?.status, question:decision?.question,
    completedCount:completedBySubject.get(String(item.id))?.length || 0,
  });
  for (const n of raw.nextDecisions?.items ?? []) {
    if (!pool.some(t => t.id === String(n.id))) pool.push(pendingSubject(n,n));
  }
  for (const t of items.filter(t => t.status === 'suspended')) pool.push(pendingSubject(t));
  const directions = dirs
    .filter((x) => {
      const d = x.date ?? x.day ?? x.directionDate ?? x.direction_date;
      // A rough date can enter the next three days overnight. It is still
      // the same direction until the business layer explicitly replaces it.
      return d >= day && d <= add(day, 6);
    })
    .map((x) => ({
      date: x.date ?? x.day ?? x.directionDate ?? x.direction_date,
      groupId: String(x.itemId ?? x.item_id ?? ''),
      groupTitle: groupMap.get(String(x.itemId ?? x.item_id ?? ''))?.title ?? '',
      text: String(x.text ?? x.direction ?? x.title ?? x.summary ?? ''),
    }))
    .filter((x) => x.text);
  const horizon = Array.from({ length: 7 }, (_, i) => add(day, i)),
    groupIds = new Set(horizon.flatMap((d) => (byDay[d] || []).map((t) => t.groupId)));
  for (const d of directions) groupIds.add(d.groupId);
  const groups = [...groupIds].filter((id) => groupMap.has(id)).map((id) => groupMap.get(id));
  // The last column collects independent actions. It is a layout lane,
  // never an item ID, timeline, write target or selectable reference.
  for (const id of groupIds) if (!groupMap.has(id))
    groups.push({id, title: id ? '关联信息缺失' : '独立行动', independent: !id, unresolved: !!id});
  const schedules = {};
  for (const x of raw.schedules ?? raw.commitments ?? []) {
    const d = x.date ?? x.day;
    if (
      !/^\d{4}-\d{2}-\d{2}$/.test(d ?? '') ||
      x.id == null ||
      ['cancelled', 'canceled', 'deleted'].includes(String(x.status).toLowerCase())
    )
      continue;
    const start = x.startTime ?? x.start,
      end = x.endTime ?? x.end;
    const fmt = (t) =>
      typeof t === 'string' && /^\d{2}:\d{2}(?::\d{2})?$/.test(t) ? t.slice(0, 5) : '';
    const a = fmt(start),
      b = fmt(end);
    const time =
      x.allDay === true
        ? '全天'
        : a && b
          ? `${a}–${b}`
          : a
            ? `${a} 开始`
            : b
              ? `${b} 结束`
              : typeof x.time === 'string' && x.time.trim()
                ? x.time
                : '时间待定';
    if (!schedules[d]) schedules[d] = [];
    const interval=raw.mind?.eventIntervals?.[x.id];
    schedules[d].push({
      id: String(x.id),
      title: title(x),
      time,
      location: typeof x.location === 'string' ? x.location : '',
      note: typeof x.note === 'string' ? x.note : '',
      startAt: interval?.startAt ?? x.startAt ?? null,
      endAt: interval?.endAt ?? x.endAt ?? null,
      allDay: x.allDay === true,
      constraint: x.constraint ?? null,
      timeZone: interval?.timeZone ?? x.timeZone ?? raw.timeZone ?? null,
    });
  }
  const validMark = v => typeof v === 'string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(v) ? v : '';
  // Older windows resolve against this snapshot's visible titles, using
  // the same filter as the recent seven days.
  function resolveDay(x) {
    return {
      p: Number.isInteger(x.plannedUnits) && x.plannedUnits >= 0 ? x.plannedUnits : null,
      a: x.completedUnits,
      goal: x.goalMet === true,
      goalAt: x.goalMet ? validMark(x.goalAt) : '',
      all: x.allMet === true,
      settled: x.settled === true,
      // Titles only resolve against visible actions in this same revision.
      // Missing membership never turns into a guessed action or a new credit.
      completed: (Array.isArray(x.completedPlan) ? x.completedPlan : [])
        .slice(0, x.completedUnits).filter(u => u && u.id && Array.isArray(u.actionIds))
        .map(u => ({
          id: String(u.id), baseline: u.baseline === true,
          markedAt: validMark(u.markedAt),
          actions: u.actionIds.map(id => all.get(String(id))).filter(a => a && done(a)).map(a => ({
            id: aid(a), title: title(a), groupId: tid(a), groupTitle: groupMap.get(tid(a))?.title || '',
          })),
        })),
    };
  }
  const growth = {};
  for (const x of raw.growthDays ?? raw.growth_days ?? []) {
    if (/^\d{4}-\d{2}-\d{2}$/.test(x.date) && Number.isInteger(x.completedUnits) && x.completedUnits >= 0)
      growth[x.date] = resolveDay(x);
  }
  const todayTasks = byDay[day] ?? [];
  if (!growth[day] && todayTasks.length && todayTasks.every((t) => t.unit)) {
    const u = [...new Set(todayTasks.map((t) => t.unit))],
      p = plans.find((p) => dateOf(p) === day)?.originalPlannedUnits;
    growth[day] = {
      p: Number.isFinite(p) ? p : null,
      a: u.filter((id) => todayTasks.filter((t) => t.unit === id).every((t) => t.done)).length,
    };
  }
  return {
    today: day,
    revision: raw.revision,
    planningIntensity: Object.keys(intensityLabels).includes(raw.planningSettings?.intensity)
      ? raw.planningSettings.intensity
      : null,
    groups,
    completedBySubject,
    tasks: todayTasks,
    future,
    pool,
    directions,
    schedules,
    growth, resolveDay,
    baselineCount,
    orders,
    preferences: (Array.isArray(raw.preferences) ? raw.preferences : [])
      .filter(
        (x) =>
          x.id != null &&
          x.status !== 'superseded' &&
          x.status !== 'rejected' &&
          x.active !== false,
      )
      .map((x) => ({
        id: String(x.id),
        title: title(x),
        source: typeof x.source === 'string' ? x.source : '',
        confirmed: x.confirmed === 1 || x.confirmed === true,
        changedAt: typeof x.changedAt === 'string' ? x.changedAt : '',
        scope: typeof x.scope === 'string' ? x.scope : '',
        version: Number.isInteger(x.version) ? x.version : null,
        validUntil: typeof x.validUntil === 'string' ? x.validUntil : '',
        evidence: typeof x.evidence === 'string' ? x.evidence : '',
        strategy: typeof x.strategy === 'string' ? x.strategy : '',
      })),
    achievements: Array.isArray(raw.achievements) ? raw.achievements : [],
    raw,
  };
}
