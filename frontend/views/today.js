const weekdayName = (offset) => '日一二三四五六'[date(offset).getDay()];

function greeting() {
  const { hour } = businessClock();
  const greeting = hour < 5 ? '夜深了' : hour < 11 ? '早安' : hour < 14 ? '午安' :
    hour < 17 ? '下午好' : hour < 19 ? '傍晚好' : '晚上好';
  return `<header class="greeting" data-hour="${hour}">
    <div><h1>${greeting}</h1>
      <time datetime="${dateKey(0)}">${dateLabel(0)}<span>星期${weekdayName(0)}</span></time>
    </div>
    <img class="coast" src="${hour < 5 || hour >= 19 ? '@asset(night.webp)' : '@asset(coast.webp)'}" alt="">
  </header>`;
}

// A leaf belongs to a unit, even when it contains several actions.
function progressLeaves() {
  const ids = units();
  if (!ids.length) return '';
  const done = completedUnits();
  return `<div class="leafrow" role="img" aria-label="完成 ${done.size} 个行动单元，共 ${ids.length} 个">
    <span class="count">${done.size} / ${ids.length}</span>
    <span class="leaves">${ids.slice(0, 8).map((id) => `<svg class="leaf ${done.has(id) ? 'filled' : ''}"
      data-unit="${esc(id)}" viewBox="0 0 18 22" aria-hidden="true">
      <path d="M2.8 19C1.1 11 5 5.3 15.5 2.1C16.8 12.6 12.2 18.5 2.8 19Z"/>
      <path class="vein" d="M2.3 20Q6 13.4 12 7"/></svg>`).join('')}</span>
    </div>`;
}

function taskRow(task, index) {
  const checked = task.done;
  const divider = index + 1 === goalCount() && index + 1 < tasks().length;
  return `<div class="task${checked ? ' done' : ''}" ${ref(task.id, taskLabel(task), 'action', 0)}>
    <button class="check" data-check="${esc(task.id)}" aria-pressed="${checked}"
      aria-label="${checked ? '撤销完成' : '完成'} ${esc(task.title)}">
      <span class="checkmark">${checked ? icon('check', 16) : ''}</span>
    </button>
    ${taskInfo(task, {edit: !checked})}
  </div>${divider ? `<div class="goal-line${goalMet() ? ' achieved' : ''}">
    <span>${goalMet() ? '基本目标已完成' : '基本目标分界线'}</span></div>` : ''}`;
}

function today() {
  return `${greeting()}
    ${dayEvents(0).length ? scheduleSection(0, 'today-events') : ''}
    <section aria-labelledby="today-heading">
      <div class="sectiontitle"><h2 id="today-heading">今日待办</h2>${progressLeaves()}</div>
      <div class="todo-list">${tasks().length ? '<svg class="vine-svg" aria-hidden="true"></svg>' + tasks().map(taskRow).join('') : `
        <div class="today-empty">
          <p>今天还没有待办</p>
          <button class="text-button" data-open-chat>${icon('ai', 19)} 和微步说说今天的打算</button>
        </div>`}</div>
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
// Solid segments join actions that earn a single leaf. The goal line breaks the stem.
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
    return `<path class="${shared ? 'same-unit' : ''}" d="M${prev.x} ${prev.y + 15} L${x} ${y - 15}"/>`;
  }).join('');
}

const stemObserver = new ResizeObserver(([entry]) => drawStem(entry.target));
function observeStem() {
  stemObserver.disconnect();
  const list = $('.todo-list');
  if (list && list.querySelector('.vine-svg')) stemObserver.observe(list);
}
