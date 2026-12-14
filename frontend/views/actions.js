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
// Fields are links to the value, not extra commands in a row of tools.
// Missing fields cost nothing in a collapsed action.
function actionField(t, key, label, value) {
  if (!editableAction(t)) return `<p><span>${label}</span>${esc(value)}</p>`;
  return `<button class="action-field" data-field="${key}" data-owner="${esc(t.id)}"
    aria-label="修改${label}，${esc(value)}"><span>${label}</span><span>${esc(value)}</span></button>`;
}

function actionLinks(t, connected) {
  const editable = editableAction(t);
  const edit = editable ? `<button type="button" class="task-edit-detail" data-detail-edit="${esc(t.id)}"${t.min==null?' data-unestimated':''}
    aria-label="编辑待办">${icon('edit', 16)}编辑</button>` : '';
  const relation = connected && t.groupId && t.groupTitle && !t.standalone;
  // A column or a similar title is not evidence of work to show. Inspect
  // the exact same history, current plan and pool as the progress view.
  const hasTrail = relation && itemThread(t.groupId).groups.some(g =>
    g.tone === 'direction' || g.listed.some(other => other.id !== t.id));
  const subject = hasTrail ? `<button type="button" class="action-thread" data-trail="${esc(t.groupId)}"
    data-from-action="${esc(t.id)}" aria-label="查看${esc(t.groupTitle)}的进展">
      <span>${esc(t.groupTitle)}</span><span>进展</span></button>` :
    relation && !String(t.title).includes(t.groupTitle)
      ? `<span class="action-parent">${esc(t.groupTitle)}</span>` : '';
  const missing = editable ? [
    [!String(t.criterion || '').trim(), 'Criterion', '标准', '完成标准'],
    [t.min == null, 'Min', '用时', '预计用时'],
    [!t.note, 'Note', '备注', '备注'],
  ].filter(([absent]) => absent).map(([,key,text,label]) =>
    `<button data-field="${key}" data-owner="${esc(t.id)}" class="empty-field" aria-label="补充${label}">
      ${icon('add',14)}${text}</button>`).join('') : '';
  const progress = t.progressTarget && connected ? `<button type="button" class="task-edit-detail" data-mind-progress="${esc(t.progressTarget)}">${icon('edit',16)}${t.progress?'更新进展':'记下进展'}</button>` : '';
  const move = editable && connected && t.unit && canReschedule(t.unit,t.id)
    ? `<button type="button" class="task-edit-detail" data-reschedule="${esc(t.unit)}" data-for-action="${esc(t.id)}"
       aria-label="调整日期，${esc(t.title)}">${icon('plan',16)}改期</button>` : '';
  if (!subject && !edit && !progress && !move) return '';
  return `<div class="detail-actions">${subject}${missing}${move}${edit}${progress}</div>`;
}

function taskInfo(t, { edit = false, showTime = true, showDetails = true,
                       todayRow = false, connected = false, orderedRow = false, footer = '' } = {}) {
  const inlineTime = todayRow || orderedRow;
  const title = String(t.title ?? ''),
    criterion = String(t.criterion ?? '').trim(),
    shortTitle = taskShort(title, 32),
    shortCriterion = taskShort(criterion, 35),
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
  const canEdit = editableAction(t);
  if (showTime && t.min != null) {
    const minutes = esc(taskDuration(t));
    meta.push(canEdit ? `<button class="fact-time" data-field="Min" data-owner="${esc(t.id)}"
      aria-label="修改预计用时，${minutes}">${minutes}</button>` :
      `<span class="fact-time" aria-label="预计 ${minutes}">${minutes}</span>`);
  }
  const metadata = meta.length ? `<span class="plan-card-meta">${meta.join(' · ')}</span>` : '';
  if (t.stageTitle && !validDeadline(t.stageDue) && !validDeadline(t.stageTarget))
    details.push(`<p><span>所属阶段</span>${esc(t.stageTitle)}</p>`);
  if (t.progress) details.push(`<p><span>最近进展</span>${esc(t.progress)}</p>`);
  if (t.prerequisites) details.push(`<p><span>前置条件</span>${esc(t.prerequisites)}</p>`);
  if (t.note) details.push(actionField(t, 'Note', '备注', t.note));
  if (hasCriterion) details.unshift(actionField(t, 'Criterion', '完成标准', criterion));
  const full = longTitle ? ` data-short="${esc(shortTitle)}" data-full="${esc(title)}"` : '';
  const heading = edit && canEdit
    ? `<button class="task-name plan-card-title" data-edit="${esc(t.id)}"${full}
        aria-label="查看详情，双击编辑 ${esc(taskLabel(t))}">${esc(shortTitle)}</button>`
    : `<div class="plan-card-title"${full}>${esc(shortTitle)}</div>`;
  const links = showDetails ? actionLinks(t, todayRow || connected) : '';
  const hasDetails = showDetails && (details.length > 0 || links || longTitle);
  return `<div class="task-info${hasDetails ? ' has-details' : ''}">
    ${inlineTime ? `<div class="action-name"${orderedRow ? planEditAttrs(t) : ''}>${heading}${metadata}</div>` : heading}
    ${hasCriterion ? `<div class="plan-card-criterion">${esc(shortCriterion)}</div>` : ''}
    ${important.length ? `<div class="task-important">${important.join('')}</div>` : ''}
    ${inlineTime ? '' : metadata}
    ${footer}
    ${hasDetails ? `<details class="plan-card-extra">
      <summary aria-label="展开或收起详情 ${esc(shortTitle)}">${icon('down', 17)}</summary>
      <div class="task-detail-body">${details.join('')}${links}</div>
    </details>` : ''}
  </div>`;
}

function eventInfo(event,calendarDay) {
  const edit = Number.isInteger(calendarDay) && event.startAt && event.endAt && event.timeZone &&
    window.weibuDataAdapter?.commands?.includes('editCalendar');
  return `<div class="event-info">
    <time>${esc(event.time)}</time>
    <div class="event-copy"><strong>${esc(event.title)}</strong>
      ${event.location ? `<span class="task-fact fact-location">地点 · ${esc(event.location)}</span>` : ''}
      ${edit ? `<button type="button" class="event-change" data-event-day="${calendarDay}"
        data-edit-event="${esc(event.id)}" aria-label="编辑日程，${esc(event.title)}">${icon('edit',14)}编辑日程</button>` : ''}
      ${event.note ? `<details class="event-detail"><summary>详情</summary><p>${esc(event.note)}</p></details>` : ''}
    </div>
  </div>`;
}

function editableAction(t) {
  return t.id && !t.done && !t.pendingItem && !t.readOnly;
}

function planEditAttrs(t) {
  return editableAction(t)
    ? ` data-edit="${esc(t.id)}" role="group" tabindex="0" aria-label="回车或双击编辑 ${esc(taskLabel(t))}"`
    : '';
}
