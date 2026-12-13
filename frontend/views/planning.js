function ordered(task, index) {
  return `<div class="ordered" ${ref(task.id, taskLabel(task), 'action', planDay)}>
    <span class="num">${String(index + 1).padStart(2, '0')}</span>
    <div class="content${task.done ? ' done-text' : ''}"${planEditAttrs(task)}>${taskInfo(task)}</div>
  </div>`;
}

function dateRange(first, last) {
  const year = (d) => date(d).getFullYear();
  const full = year(first) !== year(last) || year(first) !== year(0);
  const startYear = full ? year(first) + '年' : '';
  const endYear = year(first) !== year(last) ? year(last) + '年' : '';
  return `<span class="range-date">${startYear}${dateLabel(first)}</span> <span class="range-date">— ${endYear}${dateLabel(last)}</span>`;
}

function dateCell(offset) {
  const hasPlan = planTasks(offset).length || dayEvents(offset).length || directionsFor(offset).length;
  const active = planDay === offset;
  return `<button class="${active ? 'active' : ''}" data-day="${offset}"
    aria-pressed="${active}" aria-label="${dateLabel(offset)}，星期${weekdayName(offset)}${hasPlan ? '，有安排' : ''}">
    <small>${offset === 0 ? '今天' : weekdayName(offset)}</small><b>${date(offset).getDate()}</b>
    <span class="date-dot ${hasPlan ? 'has-plan' : ''}" aria-hidden="true"></span>
  </button>`;
}

const directionsFor = offset => businessSnapshot.directions.filter(x => x.date === dateKey(offset));
function directionList(directions) {
  return directions.map(d => `<div class="direction-band">
    ${d.groupTitle ? `<span>${esc(d.groupTitle)}</span>` : ''}${esc(d.text)}
  </div>`).join('');
}

function planPrompt(text) {
  return `<button class="text-button plan-prompt" data-open-chat>${icon('ai', 18)} ${text}</button>`;
}

function calendarView() {
  const d = planDay;
  const first = planWeek * 7;
  const actions = planTasks(d);
  const fallback = d < 0 ? '没有可显示的历史安排' : '这天尚无具体行动安排';
  const directions = directionsFor(d);
  return `<div class="plan-calendar">
    <div class="week-head">
      <button data-week="-1" aria-label="前一周">${icon('left',20)}</button>
      <strong>${dateRange(first, first + 6)}</strong>
      <button data-week="1" aria-label="后一周">${icon('right',20)}</button>
    </div>
    <div class="dates">${Array.from({length: 7}, (_, i) => dateCell(first + i)).join('')}</div>
    <div class="plan-day-body">
      <div class="day-context">
        <div class="day-reference" ${ref('day:' + dateKey(d), dateLabel(d) + ' · 当日安排','date', d)}>
          ${dateLabel(d)}<span>星期${weekdayName(d)}</span>
        </div>
        ${d ? '<button class="back-today" data-return-today>回到今天</button>' : ''}
      </div>
      ${scheduleSection(d, 'schedule-block')}
      <section class="action-block">
        <h2 class="subhead">行动安排</h2>
        ${actions.length ? actions.map(ordered).join('') : `<p class="empty">${fallback}</p>`}
      </section>
      ${!directions.length && !actions.length && d >= 0 ? planPrompt('带上这一天聊聊') : ''}
      ${directions.length ? `<section class="day-direction"><h2 class="subhead">推进方向</h2>${directionList(directions)}</section>` : ''}
    </div>
  </div>`;
}

function matrixRow(n, groups) {
  const dayLabel = ['今天', '明天', '后天'][n] || '周' + weekdayName(n);
  const label = `<th scope="row" class="matrix-date" aria-label="${dateLabel(n)}，星期${weekdayName(n)}">
    <span>${dayLabel}</span><small>${date(n).getMonth() + 1}/${date(n).getDate()}</small></th>`;
  if (n >= 3) {
    const directions = directionsFor(n);
    return `<tr class="direction-row">${label}
      <td colspan="${groups.length}" class="direction-span">
        <div class="direction-visible">${directionList(directions) || '—'}</div>
      </td>
    </tr>`;
  }
  const cells = groups.map(g => {
    const items = planTasks(n).filter(t => t.groupId === g.id);
    return `<td class="matrix-precise">${items.map(t => `
      <div class="matrix-action ${t.done ? 'matrix-done' : ''}" ${ref(t.id, taskLabel(t), 'action', n)}${planEditAttrs(t)}>
        ${taskInfo(t, {compact:true})}
      </div>`).join('')}</td>`;
  });
  return `<tr class="${n === 0 ? 'matrix-today' : ''}">${label}${cells.join('')}</tr>`;
}

function matrixView() {
  const groups = businessSnapshot.groups;
  if (!groups.some(g => g.id) && !businessSnapshot.directions.length) {
    return `<div class="empty pool-empty"><p>近三天没有行动安排，后四天暂无推进方向</p>${planPrompt('和微步商量接下来的七天')}</div>`;
  }
  return `<div class="matrix-navigation" hidden>
    <span>左右滑动查看更多事项</span>
    <button data-column="-1" aria-label="查看前面的事项">${icon('left', 18)}</button>
    <button data-column="1" aria-label="查看后面的事项">${icon('right', 18)}</button>
  </div>
  <div class="matrix-scroll" tabindex="0" role="region" aria-label="七天规划矩阵">
    <table class="matrix" style="--columns:${groups.length}">
      <colgroup><col class="matrix-date-col">${groups.map(() => '<col>').join('')}</colgroup>
      <thead><tr>
        <th scope="col" class="matrix-corner">日期</th>
        ${groups.map(g => `<th scope="col" class="matrix-group"><span ${g.id ? ref(g.id, g.title, 'group') : ''}>${esc(g.title)}</span></th>`).join('')}
      </tr></thead>
      <tbody>${[0,1,2].map(n => matrixRow(n, groups)).join('')}
        <tr class="direction-start"><th colspan="${groups.length+1}"><span class="direction-visible">后四天 · 推进方向</span></th></tr>
        ${[3,4,5,6].map(n => matrixRow(n, groups)).join('')}
      </tbody>
    </table>
  </div>`;
}

function poolRow(t) {
  const ready = !t.pendingItem && !t.overdueDay;
  let status = '';
  if (t.overdueDay) status = '原安排 ' + t.overdueDay + ' · 待调整';
  else if (t.decisionState === 'waiting_feedback') status = '等待反馈：' + (t.question || '待补充');
  else if (t.decisionState) status = '待判断下一步';
  else if (t.pendingItem) status = '已挂起';
  return `<div class="pool" ${ref(t.id, taskLabel(t), t.refType || 'pool')}>
    <div class="pool-content"${planEditAttrs(t)}>
      ${taskInfo(t)}
      ${status ? `<small class="pool-status">${esc(status)}</small>` : ''}
    </div>
    <button class="pool-arrow" data-start="${esc(t.id)}"
      aria-label="${ready ? '安排日期：' : '推进'}${esc(t.title)}">
      ${icon(ready ? 'plan' : 'ai', 19)}${ready ? '排期' : '推进'}
    </button>
  </div>`;
}

function poolView() {
  if (!pool.length) return `<div class="empty pool-empty">
    <p>暂无未定待办</p>${planPrompt('记下还没定日期的事')}</div>`;
  const ready = pool.filter(t => !t.pendingItem && !t.overdueDay);
  const other = pool.filter(t => t.pendingItem || t.overdueDay);
  const section = (label, items) => items.length ? `<section>
    <h2 class="subhead">${label} <span>${items.length}</span></h2>${items.map(poolRow).join('')}
  </section>` : '';
  return `<div class="pool-list">${section('待安排', ready)}${section('待推进', other)}</div>`;
}

function plan() {
  const views = {day: '日历', matrix: '全局', pool: '未定待办'};
  return `<div class="plan-page">
    <header class="page-head"><h1>规划</h1><img class="plan-map" src="@asset(map.webp)" alt=""></header>
    <div class="switcher" role="group" aria-label="规划视图">
      ${Object.entries(views).map(([id, title]) => `<button class="${planView === id ? 'active' : ''}"
        data-view="${id}" aria-pressed="${planView === id}">${title}</button>`).join('')}
      <span class="view-indicator" aria-hidden="true"></span>
    </div>
    <div class="plan-content">
      ${planView === 'day' ? calendarView() : planView === 'matrix' ? matrixView() : poolView()}
    </div>
  </div>`;
}
