const weekdayName = (offset) => '日一二三四五六'[date(offset).getDay()];

function daylight() {
  const { hour } = businessClock();
  return hour < 5 || hour >= 19 ? 'night' : hour >= 16 ? 'dusk' : 'day';
}

function targetSeal() {
  return '<span class="goal-seal" role="img" aria-label="基本目标已达成">达成</span>';
}

// Never infer a unit from a row, a title or a duration. Optional places
// only appear on the water once earned. A shared unit has one berth.
function todayFolds() {
  const core = goalCount();
  const all = units();
  const base = new Set(tasks().slice(0, core).map(t => t.unit).filter(Boolean));
  const done = completedUnits();
  return all.map(id => ({id, extra: !!core && !base.has(id), lit: done.has(id)}));
}

function riverView(folds) {
  const primary = folds.filter(f => !f.extra);
  const extra = folds.filter(f => f.extra && f.lit).length;
  const n = primary.filter(f => f.lit).length;
  const subject = goalCount() ? '基本目标' : '今日行动';
  const progress = primary.length ? `${subject}完成 ${n} 个行动单元，共 ${primary.length} 个${extra ? '，另完成 ' + extra + ' 个可选单元' : ''}` : '';
  const density = tasks().length <= 2 ? 'open' : tasks().length > 5 ? 'busy' : 'regular';
  const desc = progress ? `role="img" aria-label="${progress}"` : 'aria-hidden="true"';
  return `<div class="landing ${daylight()} ${density}" ${desc}>
    <div class="river-scene">${crossings(folds)}
      <svg class="shore" aria-hidden="true" viewBox="0 0 400 42" preserveAspectRatio="none">
        <path d="M0 24H50L87 23L101 24L129 23.5L150 25H219L246 24H284L266 22L283 20L303 20L316 18L290 17L281 15L249 15L275 13L303 14L320 12L351 10L340 9L301 10L328 7L370 6L400 3V44H0Z
          M261 19L248 20L216 20L222 18L257 18Z M312 5L337 3L351 3L343 5Z M150 18L169 17L187 19L163 19ZM0 14L54 17L33 18L0 17Z M18 11L62 11L71 12H43Z"/>
      </svg>
    </div>
  </div>`;
}

// When the water scrolls out, keep a pocket-size view of the basic goal.
// The visible count is only needed for legacy days beyond the berth limit.
function pocketProgress(folds) {
  const base = folds.filter(f => !f.extra);
  if (!base.length) return '';
  const visible = folds.filter(f => !f.extra || f.lit);
  if (visible.length > MAX_BERTHS) {
    const extra = visible.length - base.length;
    return `<span class="fold-total" aria-hidden="true">${base.filter(f => f.lit).length} / ${base.length}${extra ? ' · 另完成 ' + extra : ''}</span>`;
  }
  return `<span class="fold-strip" aria-hidden="true">${base.map(f =>
    `<svg class="pocket-fold${f.lit ? ' lit' : ''}" data-unit="${esc(f.id)}" viewBox="4 8 36 24">${foldLines()}</svg>`).join('')}</span>`;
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
  return `<div class="task${checked ? ' done' : ''}${core && index >= core ? ' optional' : ''}${next === index ? ' next' : ''}${note ? ' uncertain' : ''}" ${ref(task.id, taskLabel(task), 'action', 0)}>
    <button class="check" data-check="${esc(task.id)}" aria-pressed="${checked}"
      aria-label="${recovery?.text || (checked ? '撤销完成' : '完成')} ${esc(task.title)}">
      <span class="checkmark">${checked ? icon('check', 16) : ''}</span>
    </button>
    ${taskInfo(task, {edit: !checked, todayRow: true, footer: note + shared})}
  </div>${atGoal && goalMet() ? letterButton(6, true) : ''}${divider ? `<div class="goal-line${goalMet() ? ' achieved' : ''}">
    <svg aria-hidden="true" width="25" height="20" viewBox="0 0 25 20">
      <path d="M1 8q3-3 6 0t6 0 6 0 5-.5M5 13q2.5-2.5 5 0t5 0 5 0" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
    </svg><h3>可选行动</h3></div>` : ''}`;
}

function emptyToday() {
  const kept = pool.some(t => t.overdueDay);
  if (directionsFor(0).length) return `<section class="todo-list today-empty" aria-labelledby="today-heading">
    <h2 id="today-heading">今天有了方向</h2>
    <button class="first-note" data-plan-today>${icon('plan',18)}
      <span>看看今天的推进方向</span>${icon('right',18)}</button>
  </section>`;
  return `<section class="todo-list today-empty" aria-labelledby="today-heading">
    <h2 id="today-heading">今天还没有待办</h2>
    <p>${kept ? '之前的安排留在了未定待办里。' : '想做的事，可以先用一句话记下来。'}</p>
    <button class="first-note" data-open-chat>${icon('edit',19)}
      <span>和微步说说今天的打算</span>${icon('right',19)}</button>
    ${pool.length ? `<button class="text-button open-pool" data-open-pool>${icon('archive',18)}查看未定待办</button>` : ''}
  </section>`;
}

function today() {
  if (!tasks().length) return riverView([]) + relatedSubjects([],true) + emptyToday() + mindDayRow(0);
  const folds = todayFolds();
  const core = goalCount();
  const next = tasks().findIndex(t => !t.done);
  const met = goalMet();
  const header = core ? '基本目标' : '今日行动';
  const list = tasks().map((t, i) => taskRow(t, i, met ? -1 : next)).join('');
  return `${riverView(folds)}${relatedSubjects(tasks(),true)}
    <section class="today-path" aria-labelledby="today-heading">
      <div class="sectiontitle">
        <h2 id="today-heading">${header}${met ? targetSeal() : ''}</h2>
        ${pocketProgress(folds)}
      </div>
      ${mindDayRow(0)}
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

const stemObserver = new ResizeObserver(([entry]) => drawStem(entry.target));
// In a short landscape viewport the water and the sheet sit side by side.
const readingArea = new ResizeObserver(([entry]) => {
  $('#page').style.setProperty('--reading-height', entry.contentRect.height + 'px');
});
readingArea.observe($('main'));
function observeToday() {
  stemObserver.disconnect();
  const list = $('.todo-list');
  if (list && list.querySelector('.vine-svg')) stemObserver.observe(list);
}
