// A fold holds a concrete action. A wash can span dates only when a single,
// identical direction recurs without interruption on that same real subject.
function matrixHills(key) {
  let seed = riverSeed(key) % 2147483646 + 1;
  const next = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const ridge = (base, alpha) => {
    const peaks = Array.from({length:5}, () => base + next()*12);
    let d = 'M0 34';
    for (let i = 0; i <= 48; i++) {
      const j = Math.min(3, Math.floor(i/12)), t = i/12 - j;
      const h = peaks[j]*(1-t) + peaks[j+1]*t + (next()-.5)*2.7;
      d += `L${(i/48*100).toFixed(1)} ${h.toFixed(1)}`;
    }
    return `<path d="${d}V34Z" fill-opacity="${alpha}"/>`;
  };
  return `<svg aria-hidden="true" class="matrix-hills" viewBox="0 0 100 34" preserveAspectRatio="none">
    ${ridge(0,.075)}${ridge(6,.09)}${ridge(13,.125)}</svg>`;
}

function matrixAction(t,n) {
  const edit = editableAction(t);
  const meta = t.done ? icon('check',15) : [
    t.priority ? esc(t.priority) : '', t.min ? esc(taskDuration(t)) : '',
  ].filter(Boolean).join(' · ');
  const label = [taskLabel(t), t.done ? '已完成' : t.priority, t.min && taskDuration(t),
    edit ? '查看详情，回车或双击编辑' : '查看详情'].filter(Boolean).join('，');
  return `<button class="matrix-action${t.done ? ' matrix-done' : ''}"
      ${ref(t.id,taskLabel(t),'action',n)} data-peek="${n}"${edit ? ` data-edit="${esc(t.id)}"` : ''}
      aria-expanded="false" aria-controls="matrix-reader" aria-label="${esc(label)}">
    <span class="matrix-title">${esc(t.title)}</span>
    ${meta ? `<small>${meta}</small>` : ''}
    ${!t.done && validDeadline(t.actionDue) ? `<small class="matrix-due">${esc(deadlineText(t.actionDue))} 截止</small>` : ''}
  </button>`;
}

function matrixStack(tasks,n) {
  const folds = tasks.map(t => matrixAction(t,n));
  // Never fold away a completed action, an urgent task or a real deadline.
  // A single-lane view has the space to read every note without another tap.
  if (folds.length < 3 || businessSnapshot.groups.length < 2) return folds.join('');
  let keep = 1;
  tasks.forEach((t,i) => {
    if (t.done || t.priority || validDeadline(t.actionDue)) keep = i+1;
  });
  const count = folds.length-keep;
  if (count < 2) return folds.join('');
  return `${folds.slice(0,keep).join('')}
    <button class="matrix-pile" data-stack="${esc(tasks[keep].id)}" aria-expanded="false">
      <span>另 ${count} 项</span><span>收起</span>${icon('down',15)}
    </button>
    <div class="matrix-tail">${folds.slice(keep).join('')}</div>`;
}

function matrixColumn(g,index) {
  const tone = g.independent || g.unresolved ? 'slate' : ['jade','clay','lake','reed','iris'][index%5];
  const subject = g.id && !g.unresolved;
  const content = subject ? `<button data-open-trail="${esc(g.id)}" aria-label="查看${esc(g.title)}的进展">
    <span>${esc(g.title)}</span>${icon('trail',14)}</button>` : esc(g.title);
  const head = `<th scope="col" class="matrix-group ${tone}">
    <span ${subject ? ref(g.id,g.title,'group') : ''}>${content}</span></th>`;
  const days = Array.from({length:7},(_,i) => {
    const tasks = planTasks(i).filter(t => t.groupId === g.id);
    const hints = directionsFor(i).filter(t => t.groupId === g.id);
    const single = subject && !tasks.length && hints.length === 1 ? hints[0].text : '';
    return {tasks,hints,single};
  });
  const cells = days.map(({tasks,hints,single},i) => {
    if (single && i !== 3 && days[i-1]?.single === single) return '';
    let span = 1;
    while (single && i+span !== 3 && days[i+span]?.single === single) span++;
    const when = dateLabel(i) + (span > 1 ? '至'+dateLabel(i+span-1) : '');
    const suggestions = hints.map(h => `<div class="matrix-hint">
      <span class="sr-only">${when}，推进方向，</span>${esc(h.text)}${matrixHills(`${g.id}/${h.date}`)}
    </div>`).join('');
    const className = `matrix-cell ${tone}${!subject ? ' matrix-separate' : ''}${single ? ' wash' : ''}`;
    return `<td class="${className}" rowspan="${span}">${matrixStack(tasks,i)}${suggestions}</td>`;
  });
  return {head,cells};
}

function matrixRow(n,columns) {
  const label = ['今天','明天','后天'][n] || '周' + weekdayName(n);
  const stamp = dateLabel(n) + '，星期' + weekdayName(n);
  return `<tr class="${n === 0 ? 'matrix-today' : n === 3 ? 'direction-start' : ''}">
    <th scope="row" class="matrix-date" aria-label="${stamp}">
      <div class="matrix-stamp" ${ref('day:'+dateKey(n),dateLabel(n)+' · 当日安排','date',n)}>
        <button data-concrete="${n}" aria-label="查看${stamp}的规划">
          <span>${label}</span><small>${date(n).getMonth()+1}/${date(n).getDate()}</small>
        </button>
      </div>
    </th>${columns.map(c => c.cells[n]).join('')}</tr>`;
}

function matrixView() {
  const cols = businessSnapshot.groups.map(matrixColumn);
  if (!cols.length) {
    return `<div class="empty pool-empty"><p>未来七天还没有安排</p>${planPrompt('和微步商量接下来的七天')}</div>`;
  }
  return `<div class="matrix-leaf">
    <span class="matrix-position sr-only" aria-live="polite"></span>
    <div class="matrix-scroll" tabindex="0" role="region" aria-label="七天规划矩阵，可左右浏览事项">
      <table class="matrix" style="--columns:${cols.length}">
        <caption class="sr-only">前三天的行动和后四天的推进方向。折角为具体行动，淡墨为方向。</caption>
        <colgroup><col class="matrix-date-col">${cols.map(() => '<col>').join('')}</colgroup>
        <thead><tr><th scope="col" class="matrix-corner"><span class="sr-only">日期</span>
          <i aria-hidden="true"></i></th>${cols.map(c => c.head).join('')}</tr></thead>
        <tbody>${[0,1,2].map(n => matrixRow(n,cols)).join('')}</tbody>
        <tbody class="matrix-later">${[3,4,5,6].map(n => matrixRow(n,cols)).join('')}</tbody>
      </table>
    </div>
    <aside id="matrix-reader" aria-label="行动详情" hidden></aside>
  </div>`;
}

// A narrow column is good at showing time and continuity, poor for reading
// standards and conditions. Unfold the selected action to the full page width.
function matrixDetail(t,n) {
  const details = [
    ['完成标准', t.criterion && !String(t.title).includes(t.criterion) ? t.criterion : ''],
    ['阶段',t.stageTitle], ['地点', t.location], ['前置条件', t.prerequisites],
    ...(t.essential || []).map(x => ['必要条件',x]),
    ['行动截止',t.actionDue], ['阶段截止',t.stageDue],
    ['阶段目标日',!t.stageDue && t.stageTarget], ['事项截止',t.itemDue], ['备注',t.note],
  ];
  const meta = [dateLabel(n), t.done ? '已完成' : t.priority, t.min ? '预计 '+taskDuration(t) : ''].filter(Boolean);
  return `<header><span>${esc(meta.join(' · '))}</span>
    ${editableAction(t) ? `<button data-matrix-edit>${icon('edit',15)}编辑</button>` : ''}
    <button data-fold aria-label="收起行动详情">${icon('down',20)}</button></header>
    <h3>${esc(t.title)}</h3>
    ${details.filter(([,value]) => value).map(([label,value]) =>
      `<p><span>${label}</span>${esc(value)}</p>`).join('')}`;
}
