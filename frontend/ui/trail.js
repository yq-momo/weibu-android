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
  for (let day = -6; day < 0; day++) {
    const facts = businessSnapshot.growth[dateKey(day)];
    const completed = facts?.completed?.flatMap(u => u.actions) || [];
    add(dateLabel(day), completed, 'passed', day);
  }
  for (let day = 0; day < 7; day++) {
    const label = ['今天','明天','后天'][day] || dateLabel(day);
    add(label, planTasks(day), day ? 'future' : 'present', day);
    add(label, directionsFor(day), 'direction', day);
  }
  add('未定', pool.filter(t => !t.pendingItem), 'pending');
  return {name, groups};
}

function openTrail(groupId, fromAction) {
  if (!groupId || activeDialog || selection) return;
  const {name, groups} = itemThread(groupId);
  if (!groups.length) return;
  const sourceRevision = businessSnapshot.revision;
  const refs = [];
  const passages = groups.map(({label, listed, tone, offset}) => {
    const rows = listed.map(t => {
      if (tone === 'direction') return `<p class="trail-direction">方向 · ${esc(t.text)}</p>`;
      const done = tone === 'passed' || t.done;
      const index = refs.push({
        id:t.id, type:'action', label:taskLabel(t), revision:sourceRevision,
        ...(offset === null ? {} : {date:dateKey(offset)}),
      }) - 1;
      const here = fromAction && fromAction === t.id;
      return `<button data-thread-ref="${index}"${here ? ' aria-current="true"' : ''} aria-label="引用${esc(t.title)}聊聊">
        <span>${done ? '<small>已完成</small>' : ''}${esc(t.title)}
          ${t.overdueDay ? `<small>原安排 ${esc(t.overdueDay)} · 待调整</small>` : ''}</span>
        ${icon('ai',17)}</button>`;
    }).join('');
    return `<div class="thread-row ${tone}"><time>${label}</time><div class="thread-copy">${rows}</div></div>`;
  }).join('');
  openSheet('事项进展', `<div class="panelbody item-thread">
    <h3>${esc(name || '这件事')}</h3>
    <p>最近七天的完成记录、接下来一周的安排和未定行动。</p>
    <div class="thread-list">${passages}</div>
    <button class="thread-ask text-button" data-thread-item>${icon('ai',18)}带上这件事聊聊</button>
    </div>`, 'thread');
  const here = $('.thread-copy [aria-current="true"]');
  if (here) requestAnimationFrame(() => {
    if (here.isConnected) here.scrollIntoView({block:'nearest'});
  });
  const discuss = r => {
    if (businessSnapshot?.revision !== sourceRevision) {
      closeSheet();
      notify('安排有更新，请重新查看进展。');
      return;
    }
    openChat([r]);
  };
  $('#sheet').querySelectorAll('[data-thread-ref]').forEach(button =>
    button.onclick = () => discuss(refs[+button.dataset.threadRef]));
  $('[data-thread-item]').onclick = () =>
    discuss({type:'group', id:groupId, label:name || '这件事', revision:sourceRevision});
}

function bindTrail() {
  document.querySelectorAll('[data-talk]').forEach(button => button.onclick = () => {
    const node = button.closest('[data-ref]');
    if (node && !selection) openChat([elementRef(node)]);
  });
  document.querySelectorAll('[data-trail],[data-open-trail]').forEach(button =>
    button.onclick = () => openTrail(button.dataset.trail || button.dataset.openTrail, button.dataset.fromAction));
  document.querySelectorAll('[data-concrete]').forEach(button => button.onclick = () => {
    planWeek = 0;
    planDay = +button.dataset.concrete;
    switchPlanView('day');
  });
}
