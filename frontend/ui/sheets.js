function notify(s, origin = '') {
  const toast = $('#toast');
  toast.textContent = s;
  toast.dataset.origin = origin;
  toast.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('on'), 2000);
}
function dismissNotice(origin) {
  const toast = $('#toast');
  if (toast.dataset.origin === origin) toast.classList.remove('on');
}
let chatBaseH = 0;
function showChatEnd(messages) {
  // A short viewport may have a taller welcome message at large text sizes.
  // Scroll a conversation to its latest message, a welcome to its beginning.
  const populated = messages.querySelector(':scope > :not([hidden]):not(.chat-empty)');
  // The new proposal is a decision. On a short screen show its heading
  // and first change before the controls, even when the keyboard is up.
  const proposal = messages.querySelector('#approvalList:not([hidden]) > .approval-card:last-child');
  if (proposal && proposal.offsetHeight + 16 > messages.clientHeight) {
    const top = proposal.getBoundingClientRect().top - messages.getBoundingClientRect().top;
    messages.scrollTop += top - 8;
    return;
  }
  messages.scrollTop = populated ? messages.scrollHeight : 0;
}
function syncChatViewport() {
  if (activeDialog !== 'chat') return;
  const v = window.visualViewport,
    o = $('#overlay'),
    m = $('#messages'),
    h = Math.min(innerHeight, v?.height || innerHeight),
    near = m && m.scrollHeight - m.scrollTop - m.clientHeight < 100;
  chatBaseH = Math.max(chatBaseH, h);
  o.style.setProperty('--chat-vh', h + 'px');
  o.style.setProperty('--chat-top', Math.max(0, v?.offsetTop || 0) + 'px');
  const keyboard = chatBaseH - h > 100 || h < 520;
  o.classList.toggle('keyboard', keyboard);
  // The keyboard can arrive before the first sheet frame. End the entrance
  // for this opening and keep it ended when the viewport grows again.
  if (keyboard) $('#sheet').classList.add('composer-anchored');
  if (near)
    requestAnimationFrame(() => {
      if (m.isConnected && activeDialog === 'chat') showChatEnd(m);
    });
}
window.visualViewport?.addEventListener('resize', syncChatViewport);
window.visualViewport?.addEventListener('scroll', syncChatViewport);
window.addEventListener('resize', syncChatViewport);
function syncEditViewport() {
  if (!activeDialog || activeDialog === 'chat') return;
  const v = window.visualViewport;
  const overlay = $('#overlay');
  overlay.style.setProperty('--edit-vh', (v?.height || innerHeight) + 'px');
  overlay.style.setProperty('--edit-top', (v?.offsetTop || 0) + 'px');
}
window.visualViewport?.addEventListener('resize', syncEditViewport);
window.visualViewport?.addEventListener('scroll', syncEditViewport);
window.addEventListener('resize', syncEditViewport);

function syncAndroidBack() {
  window.WeibuNavigation?.setActive(Boolean(activeDialog || selection || trailState || $('#matrix-reader:not([hidden])') ||
    holdOrder?.lifted || $('.order-grip[aria-expanded="true"]')));
}
// An old WebView may still expose background controls to accessibility
// services despite aria-modal. Do not let a synthetic activation leak through.
if (!('inert' in HTMLElement.prototype)) {
  $('#app').addEventListener('click', event => {
    if (!activeDialog) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
}
let returnFocus = null;
let confirmClose = null;
let sheetWriting = false;
let placedEdit;
function releaseEdit() {
  placedEdit?.disconnect();
  placedEdit = null;
  $('#overlay').classList.remove('field-open');
  const sheet = $('#sheet');
  sheet.style.removeProperty('--field-top');
  sheet.onkeydown = null;
  delete sheet.dataset.mode;
}

// A dispatched write can already have committed. Disable dismissal until the receipt
// arrives, and only restore controls which were enabled before submission.
function lockSheet(button, label = '保存中…') {
  const controls = [...$('#sheet').querySelectorAll('button:enabled, input:enabled, textarea:enabled, select:enabled')];
  const text = button.textContent;
  sheetWriting = true;
  $('#sheet').setAttribute('aria-busy', 'true');
  controls.forEach(control => { control.disabled = true; });
  button.textContent = label;
  return () => {
    if (!button.isConnected) return;
    sheetWriting = false;
    $('#sheet').removeAttribute('aria-busy');
    controls.forEach(control => { control.disabled = false; });
    button.textContent = text;
  };
}

function openSheet(title, inner, kind) {
  releaseOrder();
  releaseEdit();
  if (activeDialog === 'letter') letterObserver.disconnect();
  if (!activeDialog) returnFocus = document.activeElement;
  confirmClose = null;
  sheetWriting = false;
  finishMotion();
  activeDialog = kind;
  riverWindow?.sync();
  syncAndroidBack();
  const chat = kind === 'chat',
    sheet = $('#sheet'),
    overlay = $('#overlay');
  sheet.removeAttribute('aria-busy');
  delete sheet.dataset.panel;
  delete sheet.dataset.readTop;
  sheet.classList.remove('reading-material','composer-anchored');
  sheet.classList.toggle('chat-sheet', chat);
  sheet.classList.toggle('letter-sheet', kind === 'letter');
  overlay.classList.toggle('letter-open', kind === 'letter');
  overlay.classList.toggle('chat-open', chat);
  overlay.classList.remove('keyboard');
  sheet.setAttribute('aria-labelledby', 'sheet-title');
  sheet.innerHTML = chat
    ? conversationHeader(title) + inner
    : `<div class="sheet-head"><h2 id="sheet-title">${title}</h2>${kind === 'edit' ? '<button id="cancel">取消</button><button id="saveEdit" class="head-save">保存</button>' : `<button id="close" aria-label="关闭">${chatGlyph('close')}</button>`}</div>${inner}`;
  overlay.classList.add('open');
  if ($('#close')) $('#close').onclick = () => closeSheet();
  if ($('#closeChat')) $('#closeChat').onclick = () => closeSheet();
  document.body.style.overflow = 'hidden';
  sheet.focus({ preventScroll: true });
  $('#app').inert = true;
  $('#app').setAttribute('aria-hidden', 'true');
  if (chat) {
    chatBaseH = window.visualViewport?.height || window.innerHeight;
    syncChatViewport();
  } else syncEditViewport();
}
function closeSheet(force = false) {
  if (!force && (sheetWriting || (confirmClose && !confirmClose()))) return;
  if (activeDialog === 'letter') letterObserver.disconnect();
  if (activeDialog === 'chat') {
    composerObserver?.disconnect();
    composerObserver = null;
    document.activeElement?.blur();
    state.draft = $('#input')?.value || '';
    state.draftRefs = activeRefs.slice();
    clearInterval(reflectionPoll);
    refreshChat = null;
    window.weibuQueueApprovals = null;
    delete $('#sheet').dataset.panel;
  }
  $('#overlay').classList.remove('open');
  $('#overlay').classList.remove('chat-open', 'keyboard', 'letter-open');
  $('#sheet').classList.remove('chat-sheet', 'letter-sheet', 'reading-material');
  releaseEdit();
  $('#sheet').removeAttribute('aria-busy');
  $('#sheet').textContent = '';
  document.body.style.overflow = '';
  $('#app').inert = false;
  $('#app').removeAttribute('aria-hidden');
  activeDialog = '';
  riverWindow?.sync();
  syncAndroidBack();
  confirmClose = null;
  sheetWriting = false;
  help = false;
  if (returnFocus?.isConnected) returnFocus.focus({preventScroll:true});
  returnFocus = null;
}
$('#overlay').onclick = (e) => {
  if (e.target === $('#overlay')) closeSheet();
};
// Android Back, desktop Escape and the in-page controls share the same guards.
window.weibuBack = function () {
  if (releaseOrder()) return true;
  if (activeDialog) {
    if (sheetWriting) return true;
    if (activeDialog === 'chat' && $('#sheet').classList.contains('reading-material')) $('#mindCancel')?.click();
    else if (activeDialog === 'chat' && $('#sheet').dataset.panel) showChatPanel();
    else if ($('#back')) {
      if (!confirmClose || confirmClose()) $('#back').click();
    }
    else closeSheet();
    return true;
  }
  if (selection) {
    leaveSelection();
    return true;
  }
  if (trailState) { closeTrail(); return true; }
  if (closeMatrixReader(true)) return true;
  return false;
};
document.addEventListener('keydown', e => {
  if (e.isComposing) return;
  if (e.key === 'Escape' && window.weibuBack()) e.preventDefault();
  if (e.key !== 'Tab' || !activeDialog) return;
  const targets = [...$('#sheet').querySelectorAll('button, input, textarea, select, summary, [tabindex="0"], a[href]')]
    .filter(el => !el.disabled && el.tabIndex >= 0 && el.getClientRects().length);
  const first = targets[0], last = targets[targets.length - 1];
  if (!first || document.activeElement === $('#sheet') ||
    document.activeElement === (e.shiftKey ? first : last)) {
    e.preventDefault();
    (e.shiftKey ? last : first)?.focus();
  }
});
