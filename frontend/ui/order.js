// The writer takes all live unit IDs and a count of baseline UNITS. Action
// rows, including several in one unit, cannot be used as positions.
function projectOrder(units, rows, baselineRows) {
  if (!units.length || units.length > 8) return null;
  const groups = [], seen = new Set();
  let index = 0;
  for (const u of units) {
    const ids = u.actionIds, id = u.id;
    if (!id || seen.has(id) || !Array.isArray(ids) || !ids.length) return null;
    seen.add(id);
    const members = rows.slice(index, index + ids.length);
    if (!ids.every((a, i) => members[i]?.id === String(a) && members[i].unit === id)) return null;
    const base = index < baselineRows;
    if (base && index + ids.length > baselineRows) return null;
    groups.push({ id, base, members, locked: members.some(t => t.readOnly || t.done) });
    index += members.length;
  }
  if (index !== rows.length) return null;
  return { groups, baselineCount: groups.filter(g => g.base).length };
}

function movableSlots(order, from) {
  const group = order.groups[from];
  return order.groups.map((_, i) => i).filter(i =>
    !order.groups[i].locked && order.groups[i].base === group.base);
}

// Move only through editable slots in the same band. Even jumping over a
// locked row leaves its slot and the membership of both bands unchanged.
function placement(order, from, to) {
  const slots = movableSlots(order, from);
  const indexes = order.groups.map((_, i) => i);
  if (from === to || !slots.includes(from) || !slots.includes(to)) return indexes;
  const next = slots.slice();
  next.splice(slots.indexOf(from), 1);
  next.splice(slots.indexOf(to), 0, from);
  slots.forEach((slot, i) => indexes[slot] = next[i]);
  return indexes;
}

function orderGroup(order, index, day) {
  const g = order.groups[index];
  const choices = movableSlots(order, index);
  const movable = !g.locked && choices.length > 1 && day >= 0 &&
    window.weibuDataAdapter.commands?.includes('reorderPlan');
  const num = String(index + 1).padStart(2, '0');
  const label = esc(taskShort(g.members[0].title, 28)) + (g.members.length > 1 ? '等同组行动' : '');
  const move = (by, name) => {
    const to = choices[choices.indexOf(index) + by];
    return to == null ? '' :
      `<button data-nudge="${to}" aria-label="${name} ${label}">${icon(by < 0 ? 'up' : 'down',16)}${name}</button>`;
  };
  const completed = g.members.every(t => t.done);
  const fixed = day < 0 ? '过去的安排只供回看' : completed ? '已完成，位置保留' :
    g.locked ? '同组已有行动完成，位置保留' : choices.length < 2 ? '这一区域没有其他可调序的行动' : '当前无法调整顺序';
  const grip = movable ? `<button class="order-grip" data-grip="${index}" aria-expanded="false"
    aria-controls="step-adjust-${index}" aria-label="调整顺序 ${label}" aria-describedby="order-help"
    aria-keyshortcuts="ArrowUp ArrowDown"><span>${num}</span>${icon('move',18)}</button>` :
    `<button type="button" class="order-static" aria-label="${fixed}">${completed ? icon('check',18) : num}</button>`;
  return `<div class="plan-unit${movable ? ' adjustable' : ''}" data-slot="${index}" data-unit="${esc(g.id)}">
    ${grip}
    <div class="members">
      ${g.members.map(ordered).join('')}
      ${g.members.length > 1 ? `<div class="joint">${icon('link',14)}${g.members.length} 项一起完成${g.locked && !completed ? ' · 已开始' : ''}</div>` : ''}
      ${movable ? `<div class="order-tools" id="step-adjust-${index}" hidden>${move(-1,'上移')}${move(1,'下移')}
        <button data-end-move>收起</button></div>` : ''}
    </div></div>`;
}

function dayOrder(actions, d) {
  const order = businessSnapshot.orders[dateKey(d)];
  if (!order) return `<h2 class="subhead">行动安排</h2>${actions.map(ordered).join('')}`;
  const { groups, baselineCount } = order;
  const band = (list, label) => list.length ? `<div class="order-band">
    <div class="band-heading"><h2 class="subhead">${label}</h2>${list[0] === groups[0] ? goalButton(order,d) : ''}</div>
    ${list.map(g => orderGroup(order,groups.indexOf(g),d)).join('')}</div>` : '';
  return `<span id="order-help" class="sr-only">直接拖动序号，或按住正文再拖动。也可点按序号或用方向键。同一区域内可调序，已开始的行动位置保留。</span>
    ${band(groups.slice(0,baselineCount),'基本目标')}
    ${band(groups.slice(baselineCount),baselineCount ? '可选行动' : '行动安排')}`;
}

let holdOrder = null;
function releaseOrder() {
  const wasMoving = !!holdOrder?.lifted;
  holdOrder?.cancel();
  const opened = $('.order-grip[aria-expanded="true"]');
  if (opened) {
    opened.setAttribute('aria-expanded', 'false');
    opened.closest('.plan-unit').querySelector('.order-tools').hidden = true;
    syncAndroidBack();
  }
  return wasMoving || !!opened;
}

function showOrderTools(grip) {
  if (selection || businessBusy) return;
  const expand = grip.getAttribute('aria-expanded') !== 'true';
  releaseOrder();
  if (!expand) return;
  const box = grip.closest('.plan-unit');
  box.querySelector('.order-tools').hidden = false;
  grip.setAttribute('aria-expanded', 'true');
  syncAndroidBack();
  box.scrollIntoView({block:'nearest', behavior: reducedMotion() ? 'auto' : 'smooth'});
}

async function saveOrder(from, to, keepTools) {
  if (businessBusy || selection || activeDialog || page !== 'plan' || planView !== 'day') return;
  const day = dateKey(planDay), order = businessSnapshot.orders[day];
  if (!order || planDay < 0 || !order.groups[from]) return;
  const next = placement(order, from, to);
  if (next[from] === from) return;
  const subject = order.groups[from].id;
  const unitIds = next.map(i => order.groups[i].id);
  const frame = $('.action-block'), main = $('main'), scrollAtDrop = main.scrollTop;
  frame?.setAttribute('aria-busy','true');
  try {
    await commandBusiness('reorderPlan', { day, unitIds, baselineCount: order.baselineCount });
  } catch (e) {
    if (frame.isConnected) renderUpdates();
    notify('未能确认新顺序。' + e.message);
    return;
  }
  const here = frame.isConnected && !activeDialog && !selection;
  const stayed = Math.abs(main.scrollTop - scrollAtDrop) < 2;
  // Capture the drop where it has actually arrived when the receipt
  // comes back, including any scrolling during a slow write.
  const previous = new Map([...frame.querySelectorAll('.plan-unit')].map(el =>
    [el.dataset.unit, el.getBoundingClientRect().top]));
  renderUpdates();
  if (!here || page !== 'plan' || planView !== 'day' || day !== dateKey(planDay)) return;
  const current = [...document.querySelectorAll('.plan-unit')];
  const grip = current.find(el => el.dataset.unit === subject)?.querySelector('[data-grip]');
  const landed = current.findIndex(el => el.dataset.unit === subject);
  if (landed !== to) {
    notify('安排有更新，请核对当前顺序。');
    return;
  }
  if (grip && stayed) {
    grip.focus({preventScroll:true});
    if (keepTools) showOrderTools(grip);
    else {
      // A tall neighbour may leave the new position just below the fold.
      // Fit a short row, or the start of a tall one. Don't chase a reader
      // who has scrolled elsewhere while we waited for the receipt.
      const box = current[landed].getBoundingClientRect();
      const top = $('.switcher').getBoundingClientRect().bottom + 8;
      const bottom = main.getBoundingClientRect().bottom - 12;
      const height = Math.min(box.height,bottom-top);
      const delta = box.top < top ? box.top-top : Math.max(0,box.top+height-bottom);
      if (height > 0 && delta) main.scrollTop += delta;
    }
    grip.classList.add('landed');
    setTimeout(() => grip.classList.remove('landed'),1450);
  }
  if (!reducedMotion()) current.forEach(el => {
    const dy = previous.get(el.dataset.unit) - el.getBoundingClientRect().top;
    if (!Number.isFinite(dy) || !el.animate) return;
    const placed = el.dataset.unit === subject;
    if (dy || placed) el.animate([
      {transform: `translateY(${dy}px)`, backgroundColor:placed ? '#dfefe6' : 'var(--paper)'},
      {transform:'translateY(0)', backgroundColor:'var(--paper)'},
    ], {duration:placed ? 360 : 245, easing:'cubic-bezier(.18,.81,.23,1.06)'});
  });
  notify('已移到第 ' + (landed + 1) + ' 位',grip && stayed ? 'order-placed' : '');
}

// A mouse or pen can pick up the row directly. A finger scrolls normally
// until a short hold, except on the grip where it can move straight away.
function beginOrder(e, row, grip) {
  if (!e.isPrimary || e.button !== 0 || selection || businessBusy || activeDialog || holdOrder) return;
  const handle = grip.contains(e.target);
  if (!handle && e.target.closest('details[open] .task-detail-body, .order-tools, input, textarea, select')) return;
  const direct = handle || e.pointerType === 'mouse' || e.pointerType === 'pen';
  const began = e.timeStamp, holdMs = 300;
  const scrollOrigin = $('main').scrollTop;
  const from = +grip.dataset.grip, snap = businessSnapshot, day = dateKey(planDay);
  const order = snap.orders[day], band = row.closest('.order-band'), main = $('main');
  const id = e.pointerId, startX = e.clientX, startY = e.clientY;
  let y = startY, x = startX, target = from, scrollFrame = 0, timer;
  let range, rects, scrolled, top, bottom, hint, landing = 0;
  let firstOffset, drawnTarget, travelled = false;
  const tilt = e.pointerType === 'touch' || reducedMotion() ? '' : ' rotate(-.48deg) scale(1.012)';
  const op = holdOrder = {lifted:false, cancel: () => finish(false), touch: block};
  function lift() {
    if (op.lifted || holdOrder !== op) return;
    if (selection || businessBusy || !row.isConnected || snap !== businessSnapshot ||
        Math.abs(main.scrollTop-scrollOrigin) > 3) return finish(false);
    clearTimeout(timer);
    op.lifted = true;
    dismissNotice('order-interrupted');
    grip.classList.remove('landed');
    // Capture only after pickup. A tap still belongs to its original field.
    try { row.setPointerCapture(id); } catch { /* document listeners remain active */ }
    const tools = $('.order-grip[aria-expanded="true"]');
    if (tools) {
      tools.setAttribute('aria-expanded','false');
      tools.closest('.plan-unit').querySelector('.order-tools').hidden = true;
    }
    range = [...band.querySelectorAll('.plan-unit')];
    rects = range.map(el => ({
      el, i:+el.dataset.slot, box:el.getBoundingClientRect(), number:el.querySelector('[data-grip] span'),
    }));
    firstOffset = range[0].offsetTop;
    scrolled = main.scrollTop;
    top = $('.switcher').getBoundingClientRect().bottom;
    bottom = main.getBoundingClientRect().bottom;
    row.classList.add('lifted');
    band.classList.add('moving');
    band.style.setProperty('--space',row.offsetHeight+'px');
    hint = document.createElement('div');
    hint.className = 'order-notice';
    hint.setAttribute('role','status');
    $('#app').append(hint);
    hint.style.setProperty('--under-head', (top - $('#app').getBoundingClientRect().top + 8) + 'px');
    syncAndroidBack();
    update();
  }
  function update() {
    if (!op.lifted) return;
    const dy = y - startY + main.scrollTop - scrolled;
    const at = rects.find(r => r.i === from);
    // The finger can start anywhere on a tall note. Use the contact point,
    // not its geometric centre. A small landing margin at either end must
    // never extend into an adjacent band.
    const contact = y + main.scrollTop - scrolled;
    const first = rects[0], last = rects[rects.length-1];
    let hovered = rects.find(r => contact >= r.box.top && contact < r.box.bottom);
    if (!hovered && contact < first.box.top && contact >= first.box.top-32) hovered = first;
    if (!hovered && contact >= last.box.bottom && contact <= last.box.bottom+32) hovered = last;
    if (Math.abs(dy)<4) hovered = at;
    const outside = x < at.box.left-32 || x > at.box.right+32 || y < top-12 || y > bottom+12;
    const locked = hovered && order.groups[hovered.i].locked;
    target = outside || locked || !hovered ? from : hovered.i;
    const text = outside ? '松开取消' : locked ? '这组行动已开始，位置保留' :
      !hovered ? '只调整同一区域内的顺序' : target === from ? '松开保持原位' : '移到第 ' + (target + 1) + ' 位';
    if (text !== hint.textContent) hint.textContent = text;
    hint.classList.toggle('higher',y > bottom - 106);
    // Between slots only the picked row moves. Keep the others on their
    // existing animation and avoid a layout read after every style change.
    row.style.transform = `translateY(${dy}px)` + tilt;
    if (target === drawnTarget) return;
    drawnTarget = target;
    const index = placement(order, from, target);
    let dest = rects[0].box.top;
    for (const r of rects) {
      const destRow = rects.find(box => box.i === index[r.i]);
      if (destRow.i === from) {
        landing = dest - destRow.box.top;
        band.style.setProperty('--opening',(dest - rects[0].box.top + firstOffset) + 'px');
      }
      // Show slot numbers in their prospective order. Keep data-grip and
      // keyboard actions anchored to the saved order until we have a receipt.
      const num = String(r.i + 1).padStart(2, '0');
      if (destRow.number && destRow.number.textContent !== num) destRow.number.textContent = num;
      if (destRow.i !== from) destRow.el.style.transform = `translateY(${dest - destRow.box.top}px)`;
      dest += destRow.box.height;
    }
  }
  function scroll() {
    scrollFrame = 0;
    if (!op.lifted || !row.isConnected) return;
    const dir = y < top+40 ? -1 : y > bottom-52 ? 1 : 0;
    if (!dir) return;
    const previous = main.scrollTop;
    const edge = dir > 0 ? rects[rects.length-1].box.bottom-bottom+16 : rects[0].box.top-top-16;
    const room = dir*(edge+scrolled-previous);
    if (room <= 1) return;
    main.scrollTop += dir * Math.min(6,room);
    if (main.scrollTop === previous) return;
    update();
    scrollFrame = requestAnimationFrame(scroll);
  }
  function move(event) {
    if (event.pointerId !== id) return;
    x = event.clientX; y = event.clientY;
    const distance = Math.hypot(x-startX,y-startY);
    if (!travelled && distance > (direct ? 4 : 11)) {
      travelled = true;
      if (!direct) {
        // WebView can batch a long hold with a large move. It can also
        // deliver an early swipe after the lift timer. Check when the
        // finger first left the slop area in both cases.
        const first = event.getCoalescedEvents?.().find(p =>
          Math.hypot(p.clientX-startX,p.clientY-startY) > 11) || event;
        const held = first.timeStamp - began;
        const drift = held > 220 && Math.hypot(first.clientX-startX,first.clientY-startY) < 34;
        if (held < holdMs && !drift) return finish(false);
      }
      if (!op.lifted) lift();
    }
    if (!op.lifted) return;
    update();
    if (!scrollFrame) scrollFrame = requestAnimationFrame(scroll);
  }
  function up(event) {
    if (event.pointerId !== id) return;
    if (op.lifted) move(event);
    finish(true);
  }
  function cancel(event) {
    if (event.type === 'lostpointercapture' && event.target !== row) return;
    if (event.pointerId !== id) return;
    const interrupted = event.type === 'pointercancel' && op.lifted && e.pointerType === 'touch';
    finish(false);
    if (interrupted && row.isConnected && !selection && !activeDialog)
      notify(handle ? '拖动中断，点按序号也能调序' : '拖动中断，可直接拖左侧序号', 'order-interrupted');
  }
  function block(event) {
    if (event.touches.length !== 1) return finish(false);
    if (op.lifted && event.cancelable) event.preventDefault();
  }
  function finish(drop) {
    if (holdOrder !== op) return;
    clearTimeout(timer);
    cancelAnimationFrame(scrollFrame);
    holdOrder = null;
    document.removeEventListener('pointermove',move,true);
    document.removeEventListener('pointerup',up,true);
    document.removeEventListener('pointercancel',cancel,true);
    row.removeEventListener('lostpointercapture',cancel);
    if (row.hasPointerCapture(id)) row.releasePointerCapture(id);
    window.removeEventListener('blur',op.cancel);
    if (!op.lifted) return;
    op.lifted = false;
    hint.remove();
    syncAndroidBack();
    // Suppress only the synthetic click following this lift.
    band.suppressClick = performance.now() + 400;
    const valid = drop && from !== target && row.isConnected && !businessBusy && !selection &&
      !activeDialog && snap === businessSnapshot && day === dateKey(planDay);
    row.classList.remove('lifted');
    band.classList.remove('moving');
    band.style.removeProperty('--opening');
    band.style.removeProperty('--space');
    if (valid) {
      row.classList.add('settling');
      row.style.transform = `translateY(${landing}px)`;
      saveOrder(from,target,false);
    } else {
      for (const r of rects) {
        r.el.style.removeProperty('transform');
        if (r.number) r.number.textContent = String(r.i + 1).padStart(2, '0');
      }
    }
  }
  document.addEventListener('pointermove',move,true);
  document.addEventListener('pointerup',up,true);
  document.addEventListener('pointercancel',cancel,true);
  row.addEventListener('lostpointercapture',cancel);
  window.addEventListener('blur',op.cancel);
  timer = setTimeout(lift, handle ? 165 : holdMs);
}

function bindOrder() {
  const order = page === 'plan' && planView === 'day' && businessSnapshot?.orders[dateKey(planDay)];
  if (!order) return;
  const goal = $('[data-change-goal]');
  if (goal) goal.onclick = openGoalEditor;
  document.querySelectorAll('.order-band').forEach(band => {
    // Register before contact so older WebViews know this region can take
    // over a vertical gesture. Do not block normal scrolling anywhere else.
    band.addEventListener('touchmove',e => holdOrder?.touch(e),{capture:true,passive:false});
    // A new press is intentional even immediately after a cancelled drag.
    band.addEventListener('pointerdown', () => { band.suppressClick = 0; }, true);
    band.addEventListener('click', e => {
      if (e.detail && performance.now() < band.suppressClick) {
        e.preventDefault();
        e.stopImmediatePropagation();
        band.suppressClick = 0;
      }
    }, true);
  });
  for (const mark of document.querySelectorAll('.order-static')) {
    const explain = e => {
      if (selection || activeDialog || e.target.closest('details')) return;
      e.preventDefault();
      notify(mark.getAttribute('aria-label'));
    };
    mark.closest('.plan-unit').oncontextmenu = explain;
    mark.onclick = explain;
  }
  document.querySelectorAll('[data-grip]').forEach(grip => {
    const row = grip.closest('.plan-unit'), index = +grip.dataset.grip;
    row.onpointerdown = e => beginOrder(e, row, grip);
    row.oncontextmenu = e => { if (!e.target.closest('details')) e.preventDefault(); };
    grip.onclick = () => showOrderTools(grip);
    grip.onkeydown = e => {
      if (!['ArrowDown','ArrowUp'].includes(e.key)) return;
      e.preventDefault();
      const slots = movableSlots(order, index);
      const to = slots[slots.indexOf(index) + (e.key === 'ArrowDown' ? 1 : -1)];
      if (to != null) saveOrder(index,to,false);
    };
    row.querySelectorAll('[data-nudge]').forEach(button =>
      button.onclick = () => saveOrder(index,+button.dataset.nudge,true));
    row.querySelector('[data-end-move]').onclick = () => {
      releaseOrder();
      grip.focus({preventScroll:true});
    };
  });
}
