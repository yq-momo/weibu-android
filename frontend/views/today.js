const weekdayName = (offset) => '日一二三四五六'[date(offset).getDay()];

function dayLight() {
  const { hour } = businessClock();
  const greeting = hour < 5 ? '夜深了' : hour < 11 ? '早安' : hour < 14 ? '午安' :
    hour < 17 ? '下午好' : hour < 19 ? '傍晚好' : '晚上好';
  const season = hour < 5 || hour >= 19 ? 'night' : hour >= 16 ? 'dusk' : 'day';
  return {hour, greeting, season};
}

function greeting(withPath = false) {
  const {hour, greeting, season} = dayLight();
  // Keep short appointments on the paper bank. A long title, venue, note
  // or overflow list needs a full line below the water, never a crop.
  const events = dayEvents(0);
  const bank = withPath || events.length;
  const close = events.length > 0 && events.length <= 2 && events.every(e =>
    !e.location && !e.note && Array.from(e.title || '').length <= 8);
  return `<header class="greeting ${season}${bank ? ' banked' : ''}${close ? ' beside' : ''}" data-hour="${hour}">
    <div class="river-scene" aria-hidden="true">${crossings()}</div>
    <div class="almanac"><h1>${greeting}</h1>
      <time datetime="${dateKey(0)}">${dateLabel(0)}<span>星期${weekdayName(0)}</span></time>
    </div>
    ${close ? todayAgenda() : ''}
  </header>${close ? '' : todayAgenda()}`;
}

function targetSeal() {
  return '<span class="goal-seal" role="img" aria-label="基本目标已达成">达成</span>';
}

// Count complete units, not rows. The two bands never dilute one another.
function progressFolds(list, extra = false) {
  const ids = [...new Set(list.map(t => t.unit).filter(Boolean))];
  if (!ids.length) return '';
  const done = completedUnits();
  const n = ids.filter(id => done.has(id)).length;
  return `<div class="leafrow" role="img" aria-label="${extra ? '额外' : ''}完成 ${n} 个行动单元，共 ${ids.length} 个">
    <span class="count">${extra ? (n ? (goalMet() ? '多走了 ' : '已走 ') + n + ' 步' : '') : n + ' / ' + ids.length}</span>
    <span class="leaves">${ids.slice(0, 8).map(id => `<svg class="leaf${done.has(id) ? ' filled' : ''}"
      data-unit="${esc(id)}" viewBox="0 0 22 20" aria-hidden="true">
      <path d="M1 7.5 7 9 11 4.5 15 9 21 7.5 17.5 15.5H4.5Z"/>
      <path class="crease" d="M6.5 9 11 10.8 15.6 8.8 M5 15.5 11 10.8 17 15.5"/></svg>`).join('')}</span>
  </div>`;
}

function checkRecovery(task) {
  const last = unresolvedChecks.get(task.id);
  if (!last) return null;
  if (last.revision !== businessSnapshot.revision || last.done !== task.done)
    return { synced:true, text:(task.done ? '当前已完成' : '当前未完成') + ' · 知道了' };
  return { synced:false, text:'未能确认 · ' + (task.done ? '重试撤销' : '重试完成') };
}

function taskRow(task, index, next) {
  const checked = task.done;
  const core = goalCount();
  const atGoal = index + 1 === core;
  const divider = atGoal && core < tasks().length;
  const together = task.unit && tasks().filter(t => t.unit === task.unit);
  const groupStart = together?.length > 1 && together[0] === task;
  const shared = groupStart ? `<div class="joint">${icon('link',14)}${together.filter(t => t.done).length} / ${together.length} 项 · 一起完成</div>` : '';
  const recovery = checkRecovery(task);
  const note = recovery ? `<button type="button" class="recover-check">${recovery.text}</button>` : '';
  return `<div class="task${checked ? ' done' : ''}${next === index ? ' next' : ''}${note ? ' uncertain' : ''}" ${ref(task.id, taskLabel(task), 'action', 0)}>
    <button class="check" data-check="${esc(task.id)}" aria-pressed="${checked}"
      aria-label="${recovery?.text || (checked ? '撤销完成' : '完成')} ${esc(task.title)}">
      <span class="checkmark">${checked ? icon('check', 16) : ''}</span>
    </button>
    ${taskInfo(task, {edit: !checked, todayRow: true, footer: note + shared})}
  </div>${atGoal && goalMet() ? letterButton(6, true) : ''}${divider ? `<div class="goal-line${goalMet() ? ' achieved' : ''}">
    <h3>有余力时</h3>${progressFolds(tasks().slice(core), true)}</div>` : ''}`;
}

function todayAgenda() {
  const events = dayEvents(0);
  if (!events.length) return '';
  const row = e => `<div class="event" ${ref(e.id, e.title, 'event', 0)}>${eventInfo(e)}</div>`;
  const pair = `<div class="agenda-pair">${events.slice(0,2).map(row).join('')}</div>`;
  const rest = events.length <= 2 ? '' :
    `<details class="more-events"><summary>另有 ${events.length - 2} 项日程 ${icon('down',16)}</summary>
      ${events.slice(2).map(row).join('')}</details>`;
  return `<section class="today-events"><h2 class="sr-only">现实日程</h2>${pair}${rest}</section>`;
}

function emptyToday() {
  const kept = pool.some(t => t.overdueDay);
  return `<section class="todo-list today-empty" aria-labelledby="today-heading">
    <h2 id="today-heading">今天还没有待办</h2>
    <p>${kept ? '之前的安排留在了未定待办里。' : '想做的事，可以先用一句话记下来。'}</p>
    <button class="first-note" data-open-chat>${icon('edit',19)}
      <span>和微步说说今天的打算</span>${icon('right',19)}</button>
    ${pool.length ? `<button class="text-button open-pool" data-open-pool>${icon('archive',18)}查看未定待办</button>` : ''}
  </section>`;
}

function today() {
  if (!tasks().length) return greeting() + emptyToday();
  const core = goalCount();
  const next = tasks().findIndex(t => !t.done);
  const met = goalMet();
  const header = core ? '基本目标' : '今日行动';
  const list = tasks().map((t, i) => taskRow(t, i, met ? -1 : next)).join('');
  return `${greeting(true)}
    <section class="today-path" aria-labelledby="today-heading">
      <div class="sectiontitle">
        <h2 id="today-heading">${header}${met ? targetSeal() : ''}</h2>
        ${progressFolds(core ? tasks().slice(0, core) : tasks())}
      </div>
      <div class="todo-list"><svg class="vine-svg" aria-hidden="true"></svg>${list}${!core ? letterButton(6) : ''}</div>
    </section>`;
}

function syncPinned() {
  const title = $('.sectiontitle');
  if (page !== 'today' || !title) return;
  const main = $('main');
  title.classList.toggle('pinned',
    title.getBoundingClientRect().top <= main.getBoundingClientRect().top + parseFloat(getComputedStyle(main).paddingTop) + 1);
}
$('main').addEventListener('scroll', syncPinned, { passive: true });

// Use rendered centres, including when a note opens or system font size changes.
// Solid segments join actions that share a single boat. The optional band starts a new path.
function drawStem(list) {
  const stem = list.querySelector('.vine-svg');
  if (!stem || !list.isConnected) return;
  const bounds = list.getBoundingClientRect();
  stem.setAttribute('viewBox', `0 0 ${bounds.width} ${bounds.height}`);
  const centres = [...list.querySelectorAll('.checkmark')].map(mark => {
    const box = mark.getBoundingClientRect();
    return { x: box.left + box.width/2 - bounds.left, y: box.top + box.height/2 - bounds.top };
  });
  stem.innerHTML = centres.slice(1).map(({x, y}, index) => {
    if (index + 1 === goalCount()) return '';
    const prev = centres[index];
    const unit = tasks()[index]?.unit;
    const shared = unit && unit === tasks()[index + 1]?.unit;
    const lit = tasks()[index]?.done && tasks()[index + 1]?.done;
    return `<path class="${shared ? 'same-unit' : ''}${lit ? ' lit' : ''}" d="M${prev.x} ${prev.y + 14} L${x} ${y - 14}"/>`;
  }).join('');
}

// Android font scaling can enlarge the glyphs, leaving vw and the CSS
// viewport unchanged. When seven weekday labels no longer fit across the
// sheet, there isn't room for a short appointment on the bank. Measure
// the same unbroken text in either layout, so switching cannot oscillate.
function fitAgenda() {
  const bank = $('.greeting.banked');
  if (!bank) return;
  const day = bank.querySelector('.almanac time span');
  bank.classList.toggle('large-type', day.getBoundingClientRect().width * 7 > bank.clientWidth);
}
const dayObserver = new ResizeObserver(fitAgenda);
window.addEventListener('resize', fitAgenda, {passive:true});
const stemObserver = new ResizeObserver(([entry]) => drawStem(entry.target));
function observeToday() {
  dayObserver.disconnect();
  const weekday = $('.greeting.banked .almanac time span');
  if (weekday) {
    fitAgenda();
    dayObserver.observe(weekday);
  }
  stemObserver.disconnect();
  const list = $('.todo-list');
  if (list && list.querySelector('.vine-svg')) stemObserver.observe(list);
}
