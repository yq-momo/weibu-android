// A single thread across the last week, current plan and pending pool.
// Join by item ID only. A shared title or nearby date never proves a link.
function itemThread(groupId) {
  const groups = [];
  let name = '';
  function add(label, tasks, tone, offset = null) {
    const listed = tasks.filter(t => t.groupId === groupId);
    if (!listed.length) return;
    if (!name) name = listed.find(t => t.groupTitle)?.groupTitle || '';
    groups.push({label, listed, tone, offset});
  }
  const dated = Object.entries(businessSnapshot.growth).filter(([day,facts]) =>
    day < businessSnapshot.today && facts.completed?.length).sort(([a],[b]) => a.localeCompare(b));
  for (const [key,facts] of dated) {
    const offset = Math.round((Date.parse(key)-Date.parse(businessSnapshot.today))/86400000);
    const year = key.slice(0,4);
    const label = (year === dateKey(0).slice(0,4) ? '' : year+'年') + dateLabel(offset);
    add(label, facts.completed.flatMap(u => u.actions), 'passed', offset);
  }
  const scheduled = new Set(groups.flatMap(g => g.listed.map(t => t.id)));
  for (const row of Object.values(businessSnapshot.future)) for (const a of row) scheduled.add(a.id);
  const history = businessSnapshot.completedBySubject.get(groupId) || [];
  add('此前完成',history.filter(a => !scheduled.has(a.id)),'passed');
  for (let day = 0; day < 7; day++) {
    const label = ['今天','明天','后天'][day] || dateLabel(day);
    add(label, planTasks(day), day ? 'future' : 'present', day);
    add(label, directionsFor(day), 'direction', day);
  }
  add('未定', pool.filter(t => !t.pendingItem), 'pending');
  return {name, groups};
}

// Progress is a reading surface in the app. The very same global entry,
// navigation, reference tray and Back sequence remain available here.
let trailState = null;
function showTrail() {
  if (!trailState) return;
  const {groupId,fromAction} = trailState;
  const {name,groups} = itemThread(groupId);
  const raw = businessSnapshot.raw;
  const subject = (raw.tasks || raw.items || []).find(t => String(t.id) === groupId);
  if (!subject || !name || !groups.length) return closeTrail();
  const passages = groups.map(({label,listed,tone,offset}) => {
    const rows = listed.map(t => {
      if (tone === 'direction') return `<p class="trail-direction">方向 · ${esc(t.text)}</p>`;
      const done = tone === 'passed' || t.done;
      const here = fromAction && fromAction === t.id;
      return `<div class="trail-step" ${ref(t.id,taskLabel(t),'action',offset)}${here ? ' aria-current="true"' : ''}>
        <span>${done ? '<small>已完成</small>' : ''}${esc(t.title)}
          ${t.overdueDay ? `<small>原安排 ${esc(t.overdueDay)} · 待调整</small>` : ''}</span></div>`;
    }).join('');
    const dateRef = offset === null ? '' : ref('day:'+dateKey(offset),dateLabel(offset)+' · 当日安排','date',offset);
    return `<div class="thread-row ${tone}"><time ${dateRef}>${label}</time><div class="thread-copy">${rows}</div></div>`;
  }).join('');
  const view = $('#journey');
  view.innerHTML = `<div class="thread-head">
      <button type="button" id="closeTrail" aria-label="返回${page === 'today' ? '今日' : '规划'}">${icon('left',22)}</button>
      <h2 id="journey-title">事项进展</h2></div>
    <div class="thread-subject" ${ref(groupId,name,'group')}>
      <h3>${esc(name)}</h3>${subject.outcome && subject.outcome !== name ? `<p>${esc(subject.outcome)}</p>` : ''}
      ${validDeadline(subject.due_at) ? `<p>事项截止 ${esc(deadlineText(subject.due_at))}</p>` : ''}
    </div>
    <div class="thread-list">${passages}</div>`;
  $('#closeTrail').onclick = closeTrail;
  $('#page').hidden = true;
  view.hidden = false;
  if (typeof syncAppPage === 'function') syncAppPage();
}

function openTrail(groupId,fromAction) {
  if (!groupId || activeDialog || selection || trailState) return;
  finishMotion();
  releaseOrder();
  trailState = {groupId,fromAction,scroll:$('main').scrollTop,
    left:$('.matrix-scroll')?.scrollLeft || 0, origin:document.activeElement};
  showTrail();
  syncAndroidBack();
  if (!trailState) return;
  updateSelection();
  $('main').scrollTop = 0;
  $('#closeTrail').focus({preventScroll:true});
  const here = $('#journey [aria-current="true"]');
  if (here) here.scrollIntoView({block:'nearest'});
}

function closeTrail() {
  if (!trailState) return;
  const {scroll,left,origin} = trailState;
  trailState = null;
  $('#journey').hidden = true;
  $('#journey').textContent = '';
  $('#page').hidden = false;
  if (typeof syncAppPage === 'function') syncAppPage();
  syncAndroidBack();
  updateSelection();
  if ($('.matrix-scroll')) {
    fitMatrix();
    $('.matrix-scroll').scrollLeft = left;
  }
  $('main').scrollTop = scroll;
  syncPinned();
  if (selection) $('#fab').focus({preventScroll:true});
  else if (origin?.isConnected) origin.focus({preventScroll:true});
}

function bindTrail() {
  document.querySelectorAll('[data-trail],[data-open-trail]').forEach(button =>
    button.onclick = () => openTrail(button.dataset.trail || button.dataset.openTrail, button.dataset.fromAction));
  document.querySelectorAll('[data-concrete]').forEach(button => button.onclick = () => {
    planWeek = 0;
    planDay = +button.dataset.concrete;
    switchPlanView('day');
  });
}
