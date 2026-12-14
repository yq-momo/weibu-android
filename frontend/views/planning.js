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
  const hasPlan = planTasks(offset).length || dayEvents(offset).length || directionsFor(offset).length;
  const active = planDay === offset;
  return `<button class="${active ? 'active' : ''}" data-day="${offset}"
    aria-pressed="${active}" data-ink="${!!hasPlan}" aria-label="${dateLabel(offset)}，星期${weekdayName(offset)}${hasPlan ? '，有安排' : ''}">
    <small>${offset === 0 ? '今天' : weekdayName(offset)}</small><b>${date(offset).getDate()}</b>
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

// The server already sliced each appointment to the business date. A time
// rail earns its place only on a busy day. Its lanes show simultaneous events,
// not workload, free time or a recommended start for an action.
function timetable(d) {
  const minute = (text,end) => {
    if (end && (text === '24:00' || text === '00:00')) return 1440;
    const m = String(text).match(/^([01]\d|2[0-3]):([0-5]\d)$/);
    return m ? Number(m[1])*60 + Number(m[2]) : null;
  };
  const events = dayEvents(d).map(event => {
    const [from,to] = event.time.split('–');
    const a = event.allDay ? 0 : minute(from);
    const b = event.allDay ? 1440 : minute(to,true);
    const known = a != null && b != null && b > a;
    return {event, a, b, known};
  }).sort((a,b) => (a.a ?? 1441)-(b.a ?? 1441));
  const lanes = [], timed = events.filter(e => e.known);
  for (const slot of timed) {
    const free = lanes.findIndex(end => end <= slot.a);
    slot.lane = free === -1 ? lanes.length : free;
    lanes[slot.lane] = slot.b;
    slot.overlap = timed.some(o => o !== slot && o.a < slot.b && slot.a < o.b);
  }
  const rail = timed.length > 2 || lanes.length > 1 ? `<div class="day-strip" aria-hidden="true">
    <div class="hours" style="height:${10+Math.min(4,lanes.length)*6}px">
      ${timed.map(s => `<i class="${s.overlap ? 'parallel' : ''}"
        style="left:${s.a/14.4}%;width:${(s.b-s.a)/14.4}%;top:${5+Math.min(s.lane,3)*6}px"></i>`).join('')}
    </div>
    <div class="time-labels"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>
  </div>` : '';
  const rows = events.map(({event,overlap}) => `<div class="event${overlap ? ' parallel' : ''}"
      ${ref(event.id,event.title,'event',d)}>${eventInfo(event,d)}</div>`).join('');
  return `<section class="calendar-times schedule-block" aria-label="现实日程">
    ${rail}${rows}${lanes.length > 1 ? '<p class="parallel-key">朱色时段有日程重叠</p>' : ''}
  </section>`;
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
        <span>${date(d).getFullYear() !== date(0).getFullYear() ? date(d).getFullYear()+'年' : ''}${dateLabel(d)}</span>
        ${icon('down',15)}
        <input type="date" aria-label="跳到指定日期" id="plan-date" min="1000-01-01" max="9998-12-31" value="${dateKey(d)}">
      </div>
      ${d ? '<button class="back-today" data-return-today>回今天</button>' : ''}
    </div>
    <div class="dates" role="group" aria-label="${dateKey(first)} 至 ${dateKey(first+6)}">${Array.from({length: 7}, (_, i) => dateCell(first + i)).join('')}</div>
    <div class="plan-day-body">
      ${relatedSubjects([...actions,...directions])}
      ${dayEvents(d).length ? timetable(d) :
        d < 0 || d > 6 ? '<p class="week-limit">日程只显示从今天起的七天</p>' : ''}
      <section class="action-block">
        ${mindDayRow(d)}
        ${actions.length ? dayOrder(actions,d) :
          !directions.length ? `<p class="empty">${fallback}</p>` : ''}
      </section>
      ${directions.length ? `<section class="day-direction"><h2 class="subhead">推进方向</h2>${directionList(directions)}</section>` : ''}
    </div>
  </div>`;
}

function pendingMatter(t) {
  const waiting = t.decisionState === 'waiting_feedback';
  const cue = t.paused ? t.holdReason || '暂时搁置'
    : waiting ? t.question || '等你补充' : t.completedCount ? '上一步已完成' : '还没定下第一步';
  const action = t.paused ? '恢复' : waiting ? '回应' : t.completedCount ? '继续' : '起步';
  const path = t.completedCount ? `<button class="pool-history" data-open-trail="${esc(t.id)}"
    aria-label="回看${esc(t.title)}的进展">${icon('trail',15)}回看过往行动</button>` : '';
  const extra = [t.outcome && t.outcome !== t.title && t.outcome !== cue ? t.outcome : '',
    validDeadline(t.itemDue) ? '事项截止 '+deadlineText(t.itemDue) : ''].filter(Boolean);
  return `<div class="pool pool-matter" ${ref(t.id,t.title,'group')}>
    <div class="pool-content">
      <h3 class="plan-card-title">${esc(t.title)}</h3>
      <p class="pool-cue${waiting ? ' question' : ''}">${esc(cue)}</p>
      ${extra.length ? `<small class="pool-status">${esc(extra.join(' · '))}</small>` : ''}
      ${path}
    </div>
    <button class="pool-arrow" data-start="${esc(t.id)}" aria-label="${action}，${esc(t.title)}">
      ${icon(t.paused ? 'update' : 'ai',17)}${action}
    </button>
  </div>`;
}

function poolRow(t) {
  if (t.pendingItem) return pendingMatter(t);
  const label = t.overdueDay ? '改期' : '排期';
  const delay = t.overdueDay ? `<small class="pool-status">原安排 ${esc(t.overdueDay)} · 待调整</small>` : '';
  return `<div class="pool" ${ref(t.id,taskLabel(t),t.refType || 'pool')}>
    <div class="pool-content"${planEditAttrs(t)}>
      ${taskInfo(t,{connected:true,footer:delay})}
    </div>
    <button class="pool-arrow" data-start="${esc(t.id)}"
      aria-label="${t.overdueDay ? '商量改期：' : '安排日期：'}${esc(t.title)}">
      ${icon(t.overdueDay ? 'ai' : 'plan',18)}${label}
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
    <img class="plan-map" src="@asset(map.webp)" alt=""></header>${relatedSubjects(pool)}${section('待安排', ready)}${section('待推进', other, true)}</div>`;
}

function plan() {
  const views = {day: '日历', matrix: '全局', pool: '未定待办'};
  return `<div class="plan-page">
    <div class="switcher" role="group" aria-label="规划视图">
      ${Object.entries(views).map(([id, title]) => `<button class="${planView === id ? 'active' : ''}"
        data-view="${id}" aria-pressed="${planView === id}">${id === 'pool' ? icon('archive',17) : ''}${title}</button>`).join('')}
    </div>
    <div class="plan-content">
      ${planView === 'day' ? calendarView() : planView === 'matrix' ? matrixView() : poolView()}
    </div>
  </div>`;
}
