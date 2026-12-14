function colorPost() {
  if (!businessSnapshot) return;
  const {day,hour}=businessClock();
  const {sky,low,far,ink,sun}=riverLight(day,hour);
  const style = $('#fab').style;
  style.setProperty('--sky',sky);
  style.setProperty('--low',low);
  style.setProperty('--far',far);
  style.setProperty('--blue',ink);
  style.setProperty('--sunlight',sun);
}
function postCover() {
  return `<svg class="post" width="50" height="34" viewBox="0 0 100 68" aria-hidden="true">
    <defs>
      <linearGradient id="post-edge" x2=".25" y2="1">
        <stop stop-color="var(--post-mid)"/><stop offset="1" stop-color="var(--post-deep)"/>
      </linearGradient>
      <linearGradient id="post-back" x1=".35" y1="0" x2=".47" y2="1">
        <stop stop-color="var(--post-lit)"/><stop offset=".78" stop-color="var(--post-mid)"/>
        <stop offset="1" stop-color="var(--post-deep)"/>
      </linearGradient>
      <linearGradient id="post-top" x2=".22" y2="1">
        <stop stop-color="var(--post-lit)"/><stop offset="1" stop-color="var(--post-mid)"/>
      </linearGradient>
      <linearGradient id="post-light" x2=".1" y2="1">
        <stop stop-color="var(--sky,#fff8d2)"/><stop offset=".6" stop-color="var(--low,#ffdfa0)"/>
      </linearGradient>
      <radialGradient id="post-red" cx=".3" cy=".13" r=".88">
        <stop stop-color="#ed7244"/><stop offset=".8" stop-color="#c24b27"/><stop offset="1" stop-color="#a72d16"/>
      </radialGradient>
    </defs>
    <path d="M4 11L96 7 98 62Q63 65 5 66Z" fill="#19474b" opacity=".12"/>
    <path d="M12 62L96 53 97 65 46 67 8 65Z" fill="#19474b" opacity=".075"/>
    <g transform="rotate(-3 50 34)">
      <rect x="4" y="6" width="92" height="56" rx="3" fill="var(--post-shadow)"/>
      <path class="post-lining" d="M4 7Q51 4 96 7L54 39Q50 42 46 39Z" fill="url(#post-back)"/>
      <g class="post-leaf">
        <path fill="url(#post-light)" stroke="#d1b783" d="M9 9Q30 6 91 9L90 50H10Z"/>
        <circle cx="69" cy="21" r="5.5" fill="var(--sunlight,#df6336)"/>
        <path fill="var(--far,#85a69b)" d="M11 34L32 28 36 31 44 28 55 25 64 30 73 28 79 29 90 26V49H10Z"/>
        <path fill="var(--blue,#295861)" d="M11 32Q30 32 46 44L73 33 80 33 90 30V50H11Z"/>
      </g>
      <path d="M4 8L52 40 4 61Z" fill="url(#post-edge)"/>
      <path d="M96 7L48 41 96 61Z" fill="url(#post-edge)"/>
      <path d="M5 61L43 31Q50 26 57 31L95 61Z" fill="#193e4a" opacity=".2"/>
      <path d="M4.5 60L44 33Q50 29 56 33L95.5 60Q96 62 91 62H8Q5 62 4.5 60Z" fill="url(#post-back)"/>
      <path d="M6 60L41 35M94 60L59 35" stroke="#fffadc" stroke-width="1.3" opacity=".48"/>
      <path d="M9 61Q26 60 30 57Q37 54 40 55L54 51 57 52Q73 57 79 55L92 61Z"
        fill="var(--post-deep)" opacity=".24"/>
      <path d="M22 61L38 58 52 59Q69 56 76 60L86 61Z" fill="#ffefb7" opacity=".14"/>
      <g class="post-flap">
        <path d="M4 9L47 43Q50 46 54 43L96 9V6H4Z" fill="#0f3941" opacity=".23"/>
        <path d="M4 7Q4 5 8 5H92Q96 5 96 7L54 38Q50 41 46 38Z" fill="url(#post-top)"/>
        <path d="M5 7L46 38Q50 41 54 38L95 7" fill="none" stroke="#fff7cb" stroke-width="1.2"/>
        <path d="M8 6L91 6" stroke="#fffbe1" opacity=".8"/>
        <g class="post-seal">
          <path d="M39 34Q38 21 49 21Q61 20 62 32Q62 43 51 44Q38 44 39 34Z" fill="#43392e" opacity=".34"/>
          <path d="M39 31Q40 20 50 20Q61 20 61 30Q62 41 51 42Q39 42 39 31Z" fill="url(#post-red)"/>
          <circle cx="50" cy="31" r="8.7" fill="none" stroke="#ffe4a4" stroke-width=".9"/>
          <path d="M42 29Q47 28 51 31Q54 26 58 26Q53 30 52 34L48 38 49 34Z" fill="#ffefba"/>
        </g>
      </g>
    </g>
  </svg>`;
}

function seedIcon() {
  return `${postCover()}<span class="fab-words" aria-hidden="true">
      <span class="talk-words">与微步聊</span><span class="new-words">有新消息</span>
    </span>
    <svg class="seed-icon" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <g class="seed-target"><path d="M6 6l12 12M6 18L18 6"/></g>
      <g class="seed-confirm">${icons.check}</g>
    </svg><span class="pick-word" aria-hidden="true"></span><span class="seed-count" aria-hidden="true"></span>`;
}

function chatButtonLabel(button) {
  return '与微步聊聊' + (button.classList.contains('wb-unread') ? '，有新消息' : '') +
    '，可上滑展开，长按选择对象';
}

const allowedTypes = {
  today: ['action', 'group', 'date'],
  plan: { day: ['date', 'event', 'action', 'group'], matrix: ['date', 'group', 'action'],
          pool: ['pool', 'group', 'action'] },
  growth: ['preference', 'date', 'action', 'period'],
  trail: ['group', 'date', 'action'],
};
const allowedRef = el => !!el?.dataset.ref && !el.closest('[hidden], details:not([open])') &&
  (trailState ? allowedTypes.trail : page === 'plan' ? allowedTypes.plan[planView] : allowedTypes[page])
    .includes(el.dataset.type);

let picker = null;
function updateSelection(revealLast = false) {
  if (activeMotion) finishMotion();
  syncMemoryPicker();
  const app = $('#app'), fab = $('#fab');
  const count = selected.size;
  const emptying = !count && picker?.initial;
  app.classList.toggle('selecting-mode', selection);
  fab.classList.toggle('selecting', selection);
  fab.classList.toggle('has-selection', Boolean(selection && (count || emptying)));
  if (!fab.querySelector('.seed-icon')) fab.innerHTML = seedIcon();
  fab.querySelector('.seed-count').textContent = count ? String(count) : '';
  fab.querySelector('.pick-word').textContent = count ? '引用' : emptying ? '确定' : '退出';
  fab.setAttribute('aria-label', selection
    ? count ? `已选 ${count} 项，打开带引用的聊天` : emptying ? '确认移除全部引用' : '退出选择模式'
    : chatButtonLabel(fab));
  fab.setAttribute('aria-pressed', String(selection));
  $('#hint').hidden = !selection;
  $('#cancel-selection').hidden = !count && !emptying;
  $('#hint').classList.toggle('carrying', Boolean(count));
  const hasTargets = [...document.querySelectorAll('main [data-ref]')].some(allowedRef);
  const waiting = businessError ? '重新读取后即可点选' : '正在读取可引用的内容';
  $('#selection-count').textContent = count ? `已选 ${count} 项，可跨页添加` :
    emptying ? '确定后将移除全部引用' : !businessSnapshot ? waiting :
    hasTargets ? '点选要引用的内容，可以换页' : '可以换页选择其他内容';
  paintPicker(revealLast);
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
        if (control.hasAttribute('data-inert-for-selection') || control.inert) return;
        control.dataset.inertForSelection = control.getAttribute('tabindex') || '';
        control.inert = true;
        control.setAttribute('tabindex', '-1');
        control.setAttribute('aria-hidden', 'true');
      });
    } else {
      if (el.hasAttribute('data-edit') && el.tagName !== 'BUTTON') {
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
  if ($('#plan-date')) $('#plan-date').disabled = selection;
  for (const id of ['settings', 'review', 'growthDefine', 'collaborationReflection']) {
    let btn = document.getElementById(id);
    if (btn) btn.disabled = selection;
  }
  document.querySelectorAll('[data-review-kind], .begin-review, [data-award-day], [data-open-chat]').forEach(b => b.disabled = selection);
  document.querySelectorAll('[data-grip], [data-nudge], [data-look-back], [data-letter], [data-open-trail], [data-change-goal]').forEach(b => {
    b.disabled = selection || b.dataset.blocked === 'true';
  });
}
$('main').addEventListener('click', selectionCapture, true);
function selectionCapture(e) {
  if (!selection) return;
  let el = e.target.closest('[data-ref]');
  if (!allowedRef(el)) return;
  e.stopImmediatePropagation();
  e.preventDefault();
  let r = elementRef(el),
    key = refKey(r);
  if (selected.has(key)) selected.delete(key);
  else if (selected.size >= MAX_REFERENCES) return notify('一次最多引用 30 个对象');
  else selected.set(key, r);
  updateSelection(selected.has(key));
}
$('main').addEventListener(
  'toggle',
  (e) => {
    if (selection && e.target.matches('details')) updateSelection();
  },
  true,
);
$('main').addEventListener('keydown', (e) => {
  if (selection && e.target.matches('.selectable-ref') && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault();
    e.target.click();
  }
});
function enterSelection(fromComposer = false) {
  // The envelope is ready before the first read. Keep the user's choice
  // of mode, but only offer objects once render() has the actual data.
  if (selection || activeDialog) return;
  releaseOrder();
  closeMatrixReader();
  // A long press starts an ordinary message. A picker opened *inside* a
  // review or correction edits that exact draft, without converting it.
  const draft = fromComposer || !state.draftContext?.entry ? currentDraft()
    : state.parkedDrafts.find(d => !d.context?.entry);
  selected.clear();
  for (const r of draft?.refs || []) selected.set(refKey(r),r);
  picker = {fromComposer, initial:selected.size};
  selection = true;
  syncAndroidBack();
  $('#fab').classList.add('familiar');
  updateSelection(true);
  if (fromComposer) $('#fab').focus({preventScroll:true});
}

function leaveSelection(apply = false) {
  if (!selection) return;
  const refs = [...selected.values()];
  const {fromComposer,initial} = picker;
  picker = null;
  selection = false;
  syncAndroidBack();
  selected.clear();
  updateSelection();
  if (apply && (refs.length || initial)) openChat(refs, '', null, fromComposer, true);
  else if (fromComposer) openChat();
  else $('#fab').focus({preventScroll:true});
}

$('#cancel-selection').onclick = () => leaveSelection();
const fab = $('#fab');
fab.title = '与微步聊聊 · 上滑展开，长按引用';
fab.setAttribute('aria-keyshortcuts', 'Shift+Enter');
fab.addEventListener('keydown', e => {
  if (e.shiftKey && e.key === 'Enter') {
    e.preventDefault();
    if (e.repeat) return;
    if (selection) leaveSelection();
    else enterSelection();
  }
});
// A press becomes exactly one of a tap, a hold or an upward pull. Capture
// from the first contact, so a finger leaving the small envelope can return.
let holdStart = null, suppressLetterClick = false;
function endLetterPress(block = true) {
  if (!holdStart) return;
  suppressLetterClick = block;
  clearTimeout(holdTimer);
  holdStart = holdTimer = null;
  fab.classList.remove('holding','lifting','unsealed');
  fab.style.removeProperty('--unfold');
}
window.addEventListener('pointerdown', e => {
  if (holdStart && e.pointerId !== holdStart.id) endLetterPress();
}, true);
fab.addEventListener('pointerdown', e => {
  if (e.button !== 0 || !e.isPrimary) return;
  suppressLetterClick = false;
  if (selection || activeDialog) return;
  colorPost();
  holdStart = {x:e.clientX, y:e.clientY, id:e.pointerId, lifting:false};
  fab.setPointerCapture(e.pointerId);
  fab.classList.add('holding');
  holdTimer = setTimeout(() => {
    if (!holdStart || holdStart.lifting) return;
    endLetterPress();
    enterSelection();
  }, 460);
});
function liftLetter(e) {
  if (e.pointerId !== holdStart?.id) return;
  const travel = holdStart.y-e.clientY, dx = Math.abs(holdStart.x-e.clientX);
  if (!holdStart.lifting) {
    if (Math.hypot(travel,dx) <= 11) return;
    if (travel < dx*1.25) return endLetterPress();
    clearTimeout(holdTimer);
    holdStart.lifting = true;
    fab.classList.remove('holding');
    fab.classList.add('lifting');
  }
  const pull = Math.min(1,Math.max(0,(travel-9)/33));
  const opened = travel >= 38 && travel > dx;
  if (!reducedMotion()) fab.style.setProperty('--unfold',pull.toFixed(2));
  fab.classList.toggle('unsealed',opened);
  return opened;
}
fab.addEventListener('pointermove', liftLetter);
// A fast upward pull can otherwise start the browser's fling recognizer.
// It eats the next tap (often the first keystroke or the close control).
fab.addEventListener('touchmove', e => {
  if (holdStart?.lifting && e.touches.length === 1 && e.cancelable) e.preventDefault();
}, {passive:false});
fab.addEventListener('pointerup', e => {
  if (e.pointerId !== holdStart?.id) return;
  const open = liftLetter(e);
  if (!holdStart) return;
  endLetterPress(holdStart.lifting);
  if (open && !selection && !activeDialog) openChat();
});
for (const type of ['pointercancel','lostpointercapture'])
  fab.addEventListener(type, e => {
    if (e.target === fab && e.pointerId === holdStart?.id) endLetterPress();
  });
window.addEventListener('blur', () => endLetterPress());
document.addEventListener('visibilitychange', () => { if (document.hidden) endLetterPress(); });
fab.addEventListener('contextmenu', e => e.preventDefault());
fab.onclick = e => {
  if (suppressLetterClick && e.detail) {
    suppressLetterClick = false;
    return;
  }
  if (selection) leaveSelection(true);
  else if (!activeDialog) openChat();
};
