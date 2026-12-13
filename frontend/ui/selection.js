function seedIcon() {
  return `<svg class="seed-icon" width="29" height="29" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <g class="seed-chat">${icons.ai}</g>
    <g class="seed-target"><path d="M6 6l12 12M6 18L18 6"/></g>
    <g class="seed-confirm">${icons.check}</g>
  </svg><span class="fab-label" aria-hidden="true">微步</span><span class="seed-count" aria-hidden="true"></span>`;
}

const allowedTypes = {
  today: ['action', 'event'],
  plan: { day: ['date', 'event', 'action'], matrix: ['group', 'action'], pool: ['pool', 'group', 'action'] },
  growth: ['preference'],
};
const allowedRef = (el) =>
  !!el &&
  !!el.dataset.ref &&
  el.hasAttribute('data-ref') &&
  (page === 'plan' ? allowedTypes.plan[planView] : allowedTypes[page]).includes(el.dataset.type) &&
  !el.closest('details:not([open])');
const refKey = (r) => `${r.type === 'pool' ? 'action' : r.type}:${r.id}`;
const elementRef = (el) => ({
  id: el.dataset.ref,
  label: el.dataset.label,
  type: el.dataset.type,
  ...(businessSnapshot ? { revision: businessSnapshot.revision } : {}),
  ...(el.dataset.refDate ? { date: el.dataset.refDate } : {}),
});
function updateSelection() {
  if (activeMotion) finishMotion();
  const app = $('#app'),
    fab = $('#fab');
  app.classList.toggle('selecting-mode', selection);
  fab.classList.toggle('selecting', selection);
  fab.classList.toggle('has-selection', selection && selected.size > 0);
  if (!fab.querySelector('.seed-icon')) fab.innerHTML = seedIcon();
  fab.querySelector('.seed-count').textContent = selected.size > 99 ? '99+' : String(selected.size);
  fab.setAttribute(
    'aria-label',
    selection
      ? selected.size
        ? `已选 ${selected.size} 项，打开带引用的聊天`
        : '退出选择模式'
      : '与微步聊聊，长按选择对象',
  );
  fab.setAttribute('aria-pressed', String(selection));
  $('#hint').hidden = !selection;
  const hasTargets = [...document.querySelectorAll('#page [data-ref]')].some(allowedRef);
  $('#selection-count').textContent = selected.size
    ? `已选 ${selected.size} 项，点 ✓ 开始交流`
    : hasTargets ? '点选要讨论的对象' : page === 'growth' ? '展开「渐渐懂你」或切换页面' : '可以切换页面选择对象';
  document.querySelectorAll('[data-ref]').forEach((el) => {
    const ok = selection && allowedRef(el),
      on = ok && selected.has(refKey(elementRef(el)));
    el.classList.toggle('selectable-ref', ok);
    el.classList.toggle('chosen', on);
    if (ok) {
      if (el.dataset.normalLabel == null) el.dataset.normalLabel = el.getAttribute('aria-label') || '';
      el.setAttribute('aria-label', '引用 ' + el.dataset.label);
      el.setAttribute('tabindex', '0');
      el.setAttribute('role', 'button');
      el.setAttribute('aria-pressed', String(on));
      if (!el.querySelector(':scope > .ref-indicator')) {
        const mark = document.createElement('span');
        mark.className = 'ref-indicator';
        mark.setAttribute('aria-hidden', 'true');
        mark.innerHTML = icon('check', 10);
        el.append(mark);
      }
      // Selection has one touch and accessibility target per object. Descendant
      // controls would otherwise still announce editing or completion in TalkBack.
      el.querySelectorAll('button, summary, [data-edit]').forEach(control => {
        if (control.inert) return;
        control.dataset.inertForSelection = control.getAttribute('tabindex') || '';
        control.inert = true;
        control.setAttribute('tabindex', '-1');
        control.setAttribute('aria-hidden', 'true');
      });
    } else {
      if (el.hasAttribute('data-edit')) {
        el.setAttribute('tabindex', '0');
        el.setAttribute('role', 'group');
      } else {
        el.removeAttribute('tabindex');
        el.removeAttribute('role');
      }
      el.removeAttribute('aria-pressed');
      el.querySelector(':scope > .ref-indicator')?.remove();
      if (el.dataset.normalLabel != null) {
        if (el.dataset.normalLabel) el.setAttribute('aria-label', el.dataset.normalLabel);
        else el.removeAttribute('aria-label');
        delete el.dataset.normalLabel;
      }
      el.querySelectorAll('[data-inert-for-selection]').forEach(control => {
        control.inert = false;
        const previous = control.dataset.inertForSelection;
        if (previous) control.setAttribute('tabindex', previous);
        else control.removeAttribute('tabindex');
        control.removeAttribute('aria-hidden');
        delete control.dataset.inertForSelection;
      });
    }
  });
  for (const id of ['settings', 'review', 'growthDefine', 'collaborationReflection']) {
    let btn = document.getElementById(id);
    if (btn) btn.disabled = selection;
  }
  document.querySelectorAll('[data-review-kind], .begin-review, [data-award-day], [data-open-chat]').forEach(b => b.disabled = selection);
  document.querySelectorAll('[data-grip], [data-nudge], [data-look-back], [data-letter], [data-open-trail], [data-change-goal]').forEach(b => {
    b.disabled = selection || b.dataset.blocked === 'true';
  });
}
$('#page').addEventListener('click', selectionCapture, true);
function selectionCapture(e) {
  if (!selection) return;
  let el = e.target.closest('[data-ref]');
  if (!allowedRef(el)) return;
  e.stopImmediatePropagation();
  e.preventDefault();
  let r = elementRef(el),
    key = refKey(r);
  if (selected.has(key)) selected.delete(key);
  else if (selected.size >= 30) return notify('一次最多引用 30 个对象');
  else selected.set(key, r);
  updateSelection();
}
$('#page').addEventListener(
  'toggle',
  (e) => {
    if (selection && e.target.matches('details')) updateSelection();
  },
  true,
);
$('#page').addEventListener('keydown', (e) => {
  if (selection && e.target.matches('.selectable-ref') && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault();
    e.target.click();
  }
});
let extendDraft = false;
function enterSelection(fromComposer = false) {
  releaseOrder();
  extendDraft = fromComposer;
  selection = true;
  syncAndroidBack();
  selected.clear();
  updateSelection();
}
function leaveSelection() {
  selection = false;
  syncAndroidBack();
  selected.clear();
  updateSelection();
}
$('#cancel-selection').onclick = leaveSelection;
const fab = $('#fab');
fab.setAttribute('aria-keyshortcuts', 'Shift+Enter');
fab.addEventListener('keydown', e => {
  if (e.shiftKey && e.key === 'Enter') {
    e.preventDefault();
    if (selection) leaveSelection();
    else enterSelection();
  }
});
let holdStart = null,
  suppressUntil = 0;
function cancelHold() {
  fab.classList.remove('holding');
  clearTimeout(holdTimer);
  holdTimer = null;
  holdStart = null;
}
fab.addEventListener('pointerdown', (e) => {
  if (e.button !== 0 || !e.isPrimary) return;
  suppressUntil = 0;
  holdStart = { x: e.clientX, y: e.clientY };
  if (!selection) fab.classList.add('holding');
  holdTimer = setTimeout(() => {
    if (!holdStart) return;
    suppressUntil = performance.now() + 1500;
    fab.classList.remove('holding');
    if (!selection) enterSelection();
  }, 480);
});
fab.addEventListener('pointermove', (e) => {
  if (holdStart && Math.hypot(e.clientX - holdStart.x, e.clientY - holdStart.y) > 12) cancelHold();
});
['pointerup', 'pointercancel', 'pointerleave'].forEach((n) => fab.addEventListener(n, cancelHold));
fab.addEventListener('contextmenu', (e) => e.preventDefault());
fab.onclick = () => {
  if (performance.now() < suppressUntil) {
    suppressUntil = 0;
    return;
  }
  if (selection) {
    let refs = [...selected.values()];
    const continuing = extendDraft;
    leaveSelection();
    if (refs.length) openChat(refs, '', null, continuing);
  } else openChat();
};
