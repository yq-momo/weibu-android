function ordered(task) {
  return `<div class="ordered" ${ref(task.id, taskLabel(task), 'action', planDay)}>
    <div class="content${task.done ? ' done-text' : ''}">${taskInfo(task, {connected:true, orderedRow:true})}</div>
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
  const ids = new Set(planTasks(offset).map(t => t.unit).filter(Boolean));
  const hasPlan = planTasks(offset).length || dayEvents(offset).length || directionsFor(offset).length;
  const marks = ids.size ? Array.from(ids).slice(0,8).map(() => '<i></i>').join('') :
    hasPlan ? '<i></i>' : '';
  const active = planDay === offset;
  return `<button class="${active ? 'active' : ''}" data-day="${offset}"
    aria-pressed="${active}" aria-label="${dateLabel(offset)}，星期${weekdayName(offset)}${hasPlan ? '，有安排' : ''}">
    <small>${offset === 0 ? '今天' : weekdayName(offset)}</small><b>${date(offset).getDate()}</b>
    <span class="date-dot ${hasPlan ? 'has-plan' : ''}" aria-hidden="true">${marks}</span>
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

// Event slices already use the business day. A range without both endpoints
// remains in text. The strip never implies available time or AI estimates.
function timeStrip(d) {
  const clock = text => {
    const pair = String(text).match(/^([01]\d|2[0-3]):([0-5]\d)$/);
    return pair ? Number(pair[1])*60 + Number(pair[2]) : null;
  };
  const bars = dayEvents(d).map(event => {
    const [a,b] = event.time.split('–');
    const start = event.allDay ? 0 : clock(a);
    const end = event.allDay || ((b === '00:00' || b === '24:00') && start !== null) ? 1440 : clock(b);
    if (start == null || end == null || end <= start) return '';
    return `<i style="left:${start/14.4}%;width:${(end-start)/14.4}%"></i>`;
  }).join('');
  if (!bars) return '';
  return `<div class="day-strip" aria-hidden="true">
    <div class="time-labels"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>
    <div class="hours">${Array.from({length:25},()=>'<s></s>').join('')}${bars}</div></div>`;
}

function calendarView() {
  const d = planDay;
  const first = planWeek * 7;
  const actions = planTasks(d);
  const fallback = d < 0 ? '没有可显示的历史安排' : '这天尚无具体行动安排';
  const directions = directionsFor(d);
  return `<div class="plan-calendar">
    <div class="week-head">
      <div class="day-reference" ${ref('day:' + dateKey(d), dateLabel(d) + ' · 当日安排','date', d)}>
        ${date(d).getFullYear() !== date(0).getFullYear() ? date(d).getFullYear()+'年' : ''}${dateLabel(d)}
        <button data-open-chat aria-label="带上${dateLabel(d)}的安排聊聊">${icon('ai',18)}聊这天</button>
      </div>
      ${d ? '<button class="back-today" data-return-today>回今天</button>' : ''}
      <div class="week-flip">
        <button data-week="-1" aria-label="前一周">${icon('left',20)}</button>
        <button data-week="1" aria-label="后一周">${icon('right',20)}</button>
      </div>
    </div>
    <div class="dates" role="group" aria-label="${dateKey(first)} 至 ${dateKey(first+6)}">${Array.from({length: 7}, (_, i) => dateCell(first + i)).join('')}</div>
    <div class="plan-day-body">
      ${dayEvents(d).length ? `<div class="calendar-times">${timeStrip(d)}${scheduleSection(d, 'schedule-block')}</div>` :
        d < 0 || d > 6 ? '<p class="week-limit">日程只显示从今天起的七天</p>' : ''}
      <section class="action-block">
        ${actions.length ? dayOrder(actions,d) :
          !directions.length ? `<p class="empty">${fallback}</p>` : ''}
      </section>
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
    const concrete = planTasks(n).length;
    return `<tr class="direction-row">${label}
      <td colspan="${groups.length}" class="direction-span">
        <div class="direction-visible">${directionList(directions) || (concrete ? '' : '—')}
          ${concrete ? `<button class="precise-link" data-concrete="${n}">已排 ${concrete} 项行动 ${icon('right',14)}</button>` : ''}</div>
      </td>
    </tr>`;
  }
  const cells = groups.map(g => {
    const items = planTasks(n).filter(t => t.groupId === g.id);
    return `<td class="matrix-precise">${items.map(t => `
      <div class="matrix-action ${t.done ? 'matrix-done' : ''}" ${ref(t.id, taskLabel(t), 'action', n)}${planEditAttrs(t)}>
        ${taskInfo(t, {compact:true,connected:true})}
      </div>`).join('')}</td>`;
  });
  return `<tr class="${n === 0 ? 'matrix-today' : ''}">${label}${cells.join('')}</tr>`;
}

function matrixView() {
  const groups = businessSnapshot.groups;
  const later = [3,4,5,6].some(d => planTasks(d).length);
  if (!groups.some(g => g.id) && !businessSnapshot.directions.length && !later) {
    return `<div class="empty pool-empty"><p>近三天没有行动安排，后四天暂无推进方向</p>${planPrompt('和微步商量接下来的七天')}</div>`;
  }
  return `<div class="matrix-navigation" hidden>
    <span class="matrix-position"></span>
    <span class="matrix-meter" aria-hidden="true"><i></i></span>
    <button data-column="-1" aria-label="查看前面的事项">${icon('left', 18)}</button>
    <button data-column="1" aria-label="查看后面的事项">${icon('right', 18)}</button>
  </div>
  <div class="matrix-scroll" tabindex="0" role="region" aria-label="七天规划矩阵">
    <table class="matrix" style="--columns:${groups.length}">
      <colgroup><col class="matrix-date-col">${groups.map(() => '<col>').join('')}</colgroup>
      <thead><tr>
        <th scope="col" class="matrix-corner">日期</th>
        ${groups.map(g => `<th scope="col" class="matrix-group"><span ${g.id ? ref(g.id, g.title, 'group') : ''}>${g.id ? `<button data-open-trail="${esc(g.id)}" aria-label="查看${esc(g.title)}的进展"><span>${esc(g.title)}</span>${icon('trail',14)}</button>` : esc(g.title)}</span></th>`).join('')}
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
      ${taskInfo(t,{connected:true})}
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
  const section = (label, items, wait) => items.length ? `<section${wait ? ' data-wait' : ''}>
    <h2 class="subhead">${label} <span>${items.length}</span></h2><div class="pool-paper">${items.map(poolRow).join('')}</div>
  </section>` : '';
  return `<div class="pool-list"><header class="pool-cover"><h2>先放在这里</h2>
    <img class="plan-map" src="@asset(map.webp)" alt=""></header>${section('待安排', ready)}${section('待推进', other, true)}</div>`;
}

function plan() {
  const views = {day: '日历', matrix: '全局', pool: '未定待办'};
  return `<div class="plan-page">
    <div class="switcher" role="group" aria-label="规划视图">
      <h1>规划</h1>
      ${Object.entries(views).map(([id, title]) => `<button class="${planView === id ? 'active' : ''}"
        data-view="${id}" aria-pressed="${planView === id}">${id === 'pool' ? icon('archive',17) : ''}${title}</button>`).join('')}
    </div>
    <div class="plan-content">
      ${planView === 'day' ? calendarView() : planView === 'matrix' ? matrixView() : poolView()}
    </div>
  </div>`;
}
