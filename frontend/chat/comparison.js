// Preserve the proposal's own wall time and offset. Do not parse into the
// current device timezone or hide an offset change across midnight or DST.
function proposalInterval(start,end) {
  const parse = x => {
    const m = /^(\d{4}-\d\d-\d\d)T(\d\d:\d\d)(:\d\d(?:\.\d+)?)?(Z|[+-]\d\d:\d\d)$/.exec(x);
    return m && {day:m[1], time:m[2]+(m[3] && m[3]!==':00' ? m[3] : ''),
                 zone:m[4]==='Z' ? 'UTC' : 'UTC'+m[4]};
  };
  const a=parse(start), b=parse(end);
  if (!a || !b) return '';
  const first=a.day+' '+a.time;
  const last=(a.day===b.day?'':b.day+' ')+b.time;
  return first+(a.zone===b.zone?'':' '+a.zone)+'–'+last+' '+b.zone;
}

function recordedUnitTitle(unit) {
  if (Array.isArray(unit.memberTitles) && unit.memberTitles.length)
    return unit.memberTitles.join('、');
  // Older previews contained only a generic unit label and a position.
  if (unit.title === '行动单元' && Number.isInteger(unit.position))
    return '行动单元 · 原位置 ' + unit.position;
  return unit.title;
}

// A proposal may create and schedule an action together. Resolve only
// aliases declared earlier in this same recorded proposal. They never
// become persisted IDs, "before" values or selectable actions.
function proposalMembers() {
  const planned = new Map();
  const remember = (alias, action) => {
    if (typeof action?.title !== 'string') return;
    planned.set(alias,{
      title:action.title, estimated_minutes:action.minutes, completion_criterion:action.completionCriterion,
      note:action.note, actionDueAt:action.dueAt,
    });
  };
  return ({type, payload, alias, before}) => {
    const existing = Array.isArray(before?.actions) ? before.actions : [];
    if (type === 'schedule' && Array.isArray(payload?.actionIds)) {
      const recorded = new Map(existing.map(action => [action.id,action]));
      return payload.actionIds.map(id => recorded.get(id) || planned.get(id)).filter(Boolean);
    }
    if (alias && type === 'createSingleAction') remember(alias,payload);
    if (alias && type === 'decompose' && Array.isArray(payload?.actions))
      payload.actions.forEach((action,i) => remember(`${alias}:${i}`,action));
    return existing;
  };
}

// Compare only fields in the recorded proposal. In particular, the current
// plan may already differ from what the person was asked to approve.
function compareProposal(change) {
  const {type, before, payload: next} = change;
  if (!before || !next) return null;
  const box = document.createElement('div');
  box.className = 'proposal-changes';
  const text = x => x == null || x === '' ? '未设置' : String(x);
  const date = x => text(x).replace(/^(\d{4}-\d\d-\d\d)T/, '$1 ');
  const minutes = x => Number.isFinite(x) ? x + ' 分钟' : text(x);
  const target = x => [0,1,false,true].includes(x) ? (x ? '基本目标' : '可选行动') : text(x);
  const passed = new Set();
  function pair(label, old, proposed) {
    if (old === proposed) return;
    const field = document.createElement('div');
    field.className = 'proposal-pair';
    const key = document.createElement('small');
    key.textContent = label;
    const was = document.createElement('span');
    was.textContent = old;
    const now = document.createElement('strong');
    now.textContent = proposed;
    const arrow = document.createElement('span');
    arrow.className = 'proposal-to';
    arrow.textContent = '→';
    field.append(key,was,arrow,now);
    box.append(field);
  }
  function compare(label, prior, field, display = text) {
    if (!(field in next) || !(prior in before)) return;
    pair(label, display(before[prior]), display(next[field]));
    passed.add(field);
  }
  if (type === 'editCalendar') {
    compare('日程', 'title', 'title');
    compare('开始', 'starts_at', 'startsAt', date);
    compare('结束', 'ends_at', 'endsAt', date);
    compare('时区', 'timezone', 'timezone');
    compare('地点', 'location', 'location');
    compare('备注', 'note', 'note');
  } else if (type === 'moveUnit') {
    compare('日期', 'day', 'day', date);
    // moveUnit creates a new assignment. The command's default for an
    // omitted flag is false, even when it came from the basic goal.
    if ('is_baseline' in before) {
      const from = target(before.is_baseline);
      const to = target('baseline' in next ? next.baseline : false);
      pair('归属',from,to);
      if (from !== to) passed.add('baseline');
    }
  } else if (type === 'editAction') {
    compare('行动', 'title', 'title');
    compare('预计', 'estimated_minutes', 'minutes', minutes);
    compare('完成标准', 'completion_criterion', 'completionCriterion');
    compare('备注', 'note', 'note');
    compare('截止', 'due_at', 'dueAt', date);
  } else if (type === 'editItem') {
    compare('事项', 'title', 'title');
    compare('截止', 'due_at', 'dueAt', date);
    compare('目标', 'outcome', 'outcome');
    compare('最近进展', 'progress', 'progress');
  } else if (type === 'setItemScope') {
    compare('方法范围', 'method_scope', 'scope');
  } else if (type === 'reorderPlan' && Array.isArray(before.units) && Array.isArray(next.unitIds)) {
    const list = before.units;
    const end = next.baselineCount;
    const known = next.unitIds.length === list.length && new Set(next.unitIds).size === list.length &&
      list.every(u => next.unitIds.includes(u.id) && [0,1,false,true].includes(u.is_baseline));
    if (known && Number.isInteger(end) && end >= 0 && end <= list.length) {
      const count = list.filter(u => u.is_baseline).length;
      pair('基本目标',count + ' 个单元', end + ' 个单元');
      next.unitIds.forEach((id,i) => {
        const at = list.findIndex(u => u.id === id);
        const u = list[at];
        const crossing = !!u.is_baseline !== (i < end);
        if (at === i && !crossing) return;
        const slot = (j, base) => '第 ' + (j+1) + ' 位' + (crossing ? ' · ' + target(base) : '');
        pair(recordedUnitTitle(u) || '原第 ' + (at+1) + ' 个单元', slot(at,u.is_baseline),slot(i,i<end));
      });
      if (count !== end) passed.add('baselineCount');
    }
  }
  return box.childElementCount ? {box, passed} : null;
}
