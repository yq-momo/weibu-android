const taskLabel = (t) => {
  const title = String(t.title ?? ''),
    criterion = String(t.criterion ?? '').trim();
  return criterion && !title.includes(criterion) ? title + '，' + criterion : title;
};
const taskDuration = (t) => (t.min == null ? '时长待定' : `${t.min} 分钟`);
function taskShort(value, limit) {
  const chars = Array.from(String(value ?? ''));
  return chars.length > limit ? chars.slice(0, limit).join('') + '…' : chars.join('');
}
function validDeadline(v) {
  return (
    typeof v === 'string' &&
    /^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?$/.test(v) &&
    Number.isFinite(Date.parse(v))
  );
}
function deadlineText(v) {
  if (!validDeadline(v)) return '';
  const [d, time] = v.split('T');
  const today = dateKey(0),
    delta = (Date.parse(d) - Date.parse(today)) / 86400000;
  const label =
    delta === 0
      ? '今天'
      : delta === 1
        ? '明天'
        : delta === -1
          ? '昨天'
          : Number(d.slice(5, 7)) +
            '月' +
            Number(d.slice(8, 10)) +
            '日' +
            (d.slice(0, 4) !== today.slice(0, 4) ? ' ' + d.slice(0, 4) + '年' : '');
  return label + (time ? ' ' + time.slice(0, 5) : '');
}
function deadlineNear(v) {
  return validDeadline(v) && (Date.parse(v.slice(0, 10)) - Date.parse(dateKey(0))) / 86400000 <= 2;
}
function taskInfo(t, { edit = false, compact = false, showTime = true, showDetails = true,
                       todayRow = false, connected = false, orderedRow = false, footer = '' } = {}) {
  const inlineTime = todayRow || orderedRow;
  const title = String(t.title ?? ''),
    criterion = String(t.criterion ?? '').trim(),
    shortTitle = taskShort(title, compact ? 24 : 32),
    shortCriterion = taskShort(criterion, compact ? 26 : 35),
    hasCriterion = criterion && !title.includes(criterion),
    longTitle = title !== shortTitle;
  const meta = [],
    details = [],
    important = [];
  const itemDue = t.itemDue ?? t.due,
    stageDue = t.stageDue,
    actionDue = t.actionDue;
  const addDeadline = (scope, value, name = '') => {
    if (!validDeadline(value)) return;
    const kind = scope === '阶段目标' ? '阶段目标日' : scope + '截止';
    const label = (name ? taskShort(name, 16) + ' · ' : '') + kind + ' ' + deadlineText(value);
    details.push(`<p><span>${esc(kind)}</span>${esc((name ? name + ' · ' : '') + value)}</p>`);
    if (!t.done && (scope === '行动' || deadlineNear(value)))
      important.push(
        `<span class="task-fact ${scope === '行动' ? 'fact-deadline' : 'fact-parent'}">${esc(label)}</span>`,
      );
  };
  addDeadline('行动', actionDue);
  addDeadline('阶段', stageDue, t.stageTitle);
  if (!stageDue) addDeadline('阶段目标', t.stageTarget, t.stageTitle);
  addDeadline('事项', itemDue);
  if (t.location) {
    important.push(`<span class="task-fact fact-location">地点 · ${esc(t.location)}</span>`);
    details.push(`<p><span>地点</span>${esc(t.location)}</p>`);
  }
  for (const [i, x] of (t.essential || []).entries()) {
    if (i < 2)
      important.push(`<span class="task-fact fact-condition">${esc(taskShort(x, 34))}</span>`);
    details.push(`<p><span>必要条件</span>${esc(x)}</p>`);
  }
  if ((t.essential || []).length > 2)
    important.push(
      `<span class="task-fact fact-condition">另有 ${(t.essential || []).length - 2} 项必要条件</span>`,
    );
  if (t.priority) meta.push(`<span class="fact-parent">${esc(t.priority)}</span>`);
  if (showTime && t.min != null)
    meta.push(`<span class="fact-time" aria-label="预计 ${esc(taskDuration(t))}">${icon('duration',13)}${esc(taskDuration(t))}</span>`);
  const metadata = meta.length ? `<span class="plan-card-meta">${meta.join(' · ')}</span>` : '';
  const thread = (todayRow || connected) && t.groupId && t.groupTitle;
  if (t.groupTitle && !thread) details.push(`<p><span>所属事项</span>${esc(t.groupTitle)}</p>`);
  if (t.stageTitle) details.push(`<p><span>所属阶段</span>${esc(t.stageTitle)}</p>`);
  if (t.prerequisites) details.push(`<p><span>前置条件</span>${esc(t.prerequisites)}</p>`);
  if (t.note) details.push(`<p><span>备注</span>${esc(t.note)}</p>`);
  if (hasCriterion) details.unshift(`<p><span>完成标准</span>${esc(criterion)}</p>`);
  if (longTitle) details.unshift(`<p><span>完整名称</span>${esc(title)}</p>`);
  const canEdit = editableAction(t);
  const heading = edit && canEdit
    ? `<button class="task-name plan-card-title" data-edit="${esc(t.id)}" aria-label="查看详情，双击编辑 ${esc(taskLabel(t))}">${esc(shortTitle)}</button>`
    : `<div class="plan-card-title">${esc(shortTitle)}</div>`;
  const editLink = canEdit
    ? `<button type="button" class="task-edit-detail" data-detail-edit="${esc(t.id)}" aria-label="编辑待办">${icon('edit', 16)}编辑</button>` : '';
  const discuss = (todayRow || connected) && t.id
    ? `<button type="button" class="task-edit-detail" data-talk>${icon('ai', 17)}聊聊</button>` : '';
  const line = thread ? `<button type="button" class="action-thread" data-trail="${esc(t.groupId)}"
      data-from-action="${esc(t.id)}"><span><small>所属事项</small>${esc(t.groupTitle)}</span>
      <span>${icon('trail',16)}进展${icon('right',14)}</span></button>` : '';
  const hasDetails = showDetails && (details.length > 0 || canEdit || discuss);
  return `<div class="task-info${compact ? ' task-info-compact' : ''}${hasDetails ? ' has-details' : ''}">
    ${inlineTime ? `<div class="action-name"${orderedRow ? planEditAttrs(t) : ''}>${heading}${metadata}</div>` : heading}
    ${hasCriterion && !compact ? `<div class="plan-card-criterion">${esc(shortCriterion)}</div>` : ''}
    ${todayRow && !t.done && !hasCriterion && t.groupTitle && !title.includes(t.groupTitle) ?
      `<div class="row-context">${esc(taskShort(t.groupTitle, 20))}</div>` : ''}
    ${important.length ? `<div class="task-important">${important.join('')}</div>` : ''}
    ${inlineTime || (compact && hasDetails) ? '' : metadata}
    ${footer}
    ${hasDetails ? `<details class="plan-card-extra">
      <summary aria-label="展开或收起详情 ${esc(shortTitle)}${compact && showTime && t.min != null ? '，预计 ' + esc(taskDuration(t)) : ''}">${compact ? metadata : ''}${icon('down', 17)}</summary>
      <div class="task-detail-body">${details.join('')}${line}<div class="detail-actions">${editLink}${discuss}</div></div>
    </details>` : ''}
  </div>`;
}

function eventInfo(event) {
  return `<div class="event-info">
    <time>${esc(event.time)}</time>
    <div class="event-copy"><strong>${esc(event.title)}</strong>
      ${event.location ? `<span class="task-fact fact-location">地点 · ${esc(event.location)}</span>` : ''}
      ${event.note ? `<details class="event-detail"><summary>详情</summary><p>${esc(event.note)}</p></details>` : ''}
    </div>
  </div>`;
}

function scheduleSection(day, className) {
  const events = dayEvents(day);
  const rows = events.map(event => `<div class="event" ${ref(event.id, event.title, 'event', day)}>
      ${eventInfo(event)}</div>`).join('');
  const inRange = day >= 0 && day < 7;
  return `<section class="${className}">
    <h2 class="subhead">现实日程</h2>
    ${rows || `<p class="empty">${inRange ? '暂无日程' : '仅显示从今天起七天内的现实日程'}</p>`}
  </section>`;
}

function editableAction(t) {
  return t.id && !t.done && !t.pendingItem && !t.readOnly;
}

function planEditAttrs(t) {
  return editableAction(t)
    ? ` data-edit="${esc(t.id)}" role="group" tabindex="0" aria-label="回车或双击编辑 ${esc(taskLabel(t))}"`
    : '';
}
