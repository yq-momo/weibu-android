let chatReadOnly = false;
let composerObserver = null;
let chatRequest = null,
  refreshChat = null;
const quickActions = [
  ['记录事项', '我想记录：'],
  ['调整计划', '我想调整计划：'],
  ['聊聊近况', '最近我'],
  ['使用反馈', '关于微步，我想反馈：'],
];

function quickPair(start) {
  const buttons = quickActions.slice(start, start + 2).map(([label], i) =>
    `<button type="button" data-quick="${start+i}">${quickGlyph(start+i)}${label}</button>`);
  return `<div class="quick-pair">${buttons.join('')}</div>`;
}

function carrier() {
  return '<img class="carrier" src="@asset(swallow.webp)" alt="">';
}

function referenceKind(r) {
  const kind = {action:'行动', pool:'待办', group:'事项', item:'事项', date:'日期', day:'日期',
    calendar:'日程', event:'日程', knowledge:'理解', preference:'理解', period:'时段'}[r.type] || '引用';
  const m = /^(?:\d{4})-(\d\d)-(\d\d)$/.exec(r.date || '');
  return m && ['action','event','calendar'].includes(r.type) ? `${kind} ${+m[1]}/${+m[2]}` : kind;
}

function chatLayout() {
  return `<div id="chatHelp" class="chat-help" hidden>
    <p>告诉微步你想做的事。需要你确认的提案会列出具体改动。</p>
    <p id="chatHelpConnection" hidden></p>
    <p>长按页面右下角的「微步」，选好想聊的内容，再点一次就能带进对话。也可以直接点「引用」。</p>
    <button class="text-button" data-choose-refs>引用页面内容</button>
    <p>下滑标题或点关闭回到页面。未发送的草稿只在本次打开应用期间保留。</p>
  </div>
  <div id="historyNotice" role="status" hidden></div>
  <div class="messages" id="messages" role="log" aria-label="对话" aria-live="polite">
    <div id="approvalList" hidden></div>
    <div id="chatJobList" hidden></div>
    <div class="chat-empty">
      ${carrier()}
      <h3 id="chatOpening">今天想从哪里开始？</h3>
      <p id="firstExample" hidden>比如「周五去图书馆还书，顺路取快递」</p>
      <p id="chatIntro">记下一件小事，或说说最近在忙什么。</p>
      <button id="connectFromChat" class="text-button" hidden>设置 AI 连接 ${icon('arrow',16)}</button>
      <button class="text-button" data-choose-refs>${icon('link', 18)}引用页面内容</button>
      <small class="hold-hint">也可以在页面上长按右下角的「微步」</small>
    </div>
  </div>
  <button id="appendPrompt" class="text-button" hidden></button>
  <div class="draft-mode" id="draftMode" hidden>
    <span id="modeName" role="status"></span>
    <button id="endEntry" hidden></button>
    <button id="swapDraft" hidden></button>
  </div>
  <div class="refs" id="refs" role="group" aria-label="引用对象"></div>
  <div class="quick-actions" role="group" aria-label="常用表达">
    ${quickPair(0)}${quickPair(2)}
  </div>
  <p id="chatError" role="alert" hidden></p>
  <div class="composer">
    <textarea id="input" aria-label="输入消息" placeholder="想和微步说些什么？" rows="1"></textarea>
    <button class="send" id="send" aria-label="发送">${sendGlyph()}</button>
  </div>`;
}

function pageContext() {
  return {
    schemaVersion: 1, source: 'business', page,
    ...(page === 'plan' ? { view: planView, viewDate: dateKey(planDay) } : {}),
  };
}

// Read the public connection status, never the key. An offline demo cannot
// resume its queue with a provider, even after the user closes the sheet.
async function explainConnection() {
  const intro = $('#chatIntro');
  const support = $('#chatHelpConnection');
  try {
    const config = await readModelConfig();
    if (!intro.isConnected) return;
    chatReadOnly = Boolean(config.readOnly);
    if (config.configured) {
      window.WeibuQueueUI?.draw();
      return;
    }
    intro.textContent = support.textContent = chatReadOnly
      ? '离线体验只保存消息。\n微步不会回复或更改安排。'
      : '消息先保存，不改安排。\n连上 AI 后再处理。';
    if (!chatReadOnly) {
      const configure = $('#connectFromChat');
      configure.hidden = false;
      configure.onclick = () => {
        closeSheet();
        modelSettings(true);
      };
    }
    support.hidden = false;
    window.WeibuQueueUI?.draw();
  } catch {
    // Availability is advisory. A local read failure must not block the composer.
  }
}

function currentDraft() {
  if (!state.draft && !state.draftRefs.length) return null;
  return { text:state.draft, refs:state.draftRefs.slice(), context:state.draftContext };
}
function restoreDraft(draft) {
  state.draft = draft?.text || '';
  state.draftRefs = draft?.refs.slice() || [];
  state.draftContext = draft?.context || null;
}
function parkAndResume(matches) {
  const i = state.parkedDrafts.findIndex(matches);
  const next = i < 0 ? null : state.parkedDrafts.splice(i, 1)[0];
  const draft = currentDraft();
  if (draft) state.parkedDrafts.unshift(draft);
  restoreDraft(next);
}
function draftName(entry) {
  if (entry?.type === 'review') return '复盘';
  if (entry?.type === 'correctPreference') return '纠正理解';
  if (entry?.type === 'definePreference') return '补充理解';
  return '普通对话';
}
function openChat(refs = [], prefill = '', entry = null, extend = false) {
  // Quoting a new object from the app begins an ordinary message. Only
  // the composer's own reference picker extends a special draft. Never
  // classify the user's words to decide whether a review may write data.
  if (!extend && state.draftContext?.entry) {
    if (entry) {
      // A correction must never inherit a read-only review's words or
      // references. Returning to the very same subject resumes any edits.
      const target = JSON.stringify([entry, refs.map(refKey)]);
      const matches = d => d && JSON.stringify([d.context?.entry, d.refs.map(refKey)]) === target;
      if (!matches(currentDraft())) parkAndResume(matches);
      if (state.draftContext?.entry) {
        refs = [];
        prefill = '';
        entry = null;
      }
    } else if (refs.length && !prefill) parkAndResume(d => !d.context?.entry);
  }
  const deferPrompt = Boolean(prefill && currentDraft());
  const mergeRefs = (a, b) => [...new Map([...a, ...b].map(r => [refKey(r), r])).values()];
  let entryContext = currentDraft() && state.draftContext
    ? { ...state.draftContext }
    : pageContext();
  if (entry && !deferPrompt) entryContext = { ...pageContext(), entry };
  activeRefs = mergeRefs(state.draftRefs, deferPrompt ? [] : refs);
  if (prefill && !deferPrompt) state.draft = prefill;
  help = false;
  openSheet(carrier() + '<span>与微步聊聊</span>', chatLayout(), 'chat');
  const input = $('#input'), send = $('#send');
  input.value = state.draft;
  const messages = $('#messages'), headQuote = $('.head-quote');
  const showQuoteTool = () => {
    const em = parseFloat(getComputedStyle(messages).fontSize);
    const compact = messages.clientHeight < 18.5 * em;
    messages.classList.toggle('compact-entry',compact);
    messages.classList.toggle('tiny-entry',messages.clientHeight < 7 * em);
    const ongoing = !!messages.querySelector(':scope > :not([hidden]):not(.chat-empty)');
    headQuote.hidden = !compact && !ongoing;
    messages.closest('.chat-sheet')?.classList.toggle('ongoing', ongoing || compact);
    messages.closest('.chat-sheet')?.classList.toggle('considering', !!messages.querySelector('.approval-card'));
  };
  showQuoteTool();
  composerObserver?.disconnect();
  // The IME can change the height cap without an input event. Recompute in
  // whole lines only when the available width, text metrics or cap change.
  let inputMeasure = '';
  composerObserver = new ResizeObserver(() => {
    if (!input.isConnected) return;
    showQuoteTool();
    const css = getComputedStyle(input);
    const next = [input.offsetWidth,css.maxHeight,css.fontSize,css.lineHeight].join('/');
    if (inputMeasure && inputMeasure !== next) sizeInput(false);
    inputMeasure = next;
  });
  composerObserver.observe(messages);
  composerObserver.observe(input);
  new MutationObserver(showQuoteTool).observe(messages,{childList:true, attributes:true,
    subtree:true, attributeFilter:['hidden']});
  if (deferPrompt) {
    const append = $('#appendPrompt');
    append.textContent = '加入' + draftName(entry) + '草稿 · ' + prefill;
    append.hidden = false;
    append.onclick = () => {
      activeRefs = mergeRefs(activeRefs, refs);
      entryContext = { ...pageContext(), ...(entry ? {entry} : {}) };
      input.value += (input.value ? '\n' : '') + prefill;
      append.hidden = true;
      renderRefs();
      inputState();
      input.focus();
    };
  }
  document.querySelectorAll('[data-choose-refs]').forEach(button => button.onclick = () => {
    closeSheet();
    enterSelection(true);
  });

  const {renderMessages, refreshChatJobs, refreshApprovals, isJobBusy, stopWaiting, sendDirect} =
    createChatHistory(input, syncSend);
  function renderMode() {
    const tag = entryContext.entry;
    const review = tag?.type === 'review';
    const mode = $('#draftMode'), exit = $('#endEntry'), swap = $('#swapDraft');
    const waiting = state.parkedDrafts[0];
    mode.hidden = !tag && !waiting;
    $('#sheet').dataset.mode = tag?.type || 'ordinary';
    $('#modeName').textContent = review ? '复盘 · 只读' : draftName(tag);
    exit.hidden = !tag;
    exit.textContent = review ? '退出复盘' : '切换到普通对话';
    swap.hidden = !waiting;
    swap.textContent = waiting ? '换回' + draftName(waiting.context?.entry) + '草稿' : '';
    if (state.parkedDrafts.length > 1) swap.textContent += ' · 另有' + state.parkedDrafts.length + '份';
    $('#chatOpening').textContent = review ? '一起回看，不会改动安排' :
      tag ? '哪一点需要重新理解？' :
      activeRefs.length ? '带上这些，一起聊聊' : '今天想从哪里开始？';
    const first = !tag && !activeRefs.length && page === 'today' && !tasks().length && !pool.length;
    $('#firstExample').hidden = !first;
    if (first) $('#chatOpening').textContent = '想记下什么？';
    input.placeholder = review ? '想从哪里开始回看？' : '想和微步说些什么？';
  }
  $('#endEntry').onclick = () => {
    entryContext = pageContext();
    renderMode();
    inputState();
  };
  $('#swapDraft').onclick = () => {
    if (!state.parkedDrafts.length || chatRequest || isJobBusy()) return;
    const next = state.parkedDrafts.shift();
    const draft = currentDraft();
    if (draft) state.parkedDrafts.push(draft);
    restoreDraft(next);
    entryContext = state.draftContext || pageContext();
    activeRefs = state.draftRefs.slice();
    input.value = state.draft;
    $('#appendPrompt').hidden = true;
    renderRefs();
    inputState();
  };
  function renderRefs() {
    renderMode();
    const host = $('#refs');
    host.classList.remove('show-reference');
    host.innerHTML = activeRefs
      .map(
        (r, i) =>
          `<span class="chip"><button class="ref-label" aria-expanded="false" title="${esc(r.label)}">
            <small>${esc(referenceKind(r))}</small><span>${esc(r.label)}</span></button>
            <button data-remove="${i}" aria-label="移除引用 ${esc(r.label)}">${chatGlyph('close')}</button></span>`,
      )
      .join('');
    host.querySelectorAll('.ref-label').forEach(button => button.onclick = () => {
      const on = button.getAttribute('aria-expanded') !== 'true';
      host.classList.toggle('show-reference',on);
      host.querySelectorAll('.ref-label').forEach(other => other.setAttribute('aria-expanded', String(other === button && on)));
      button.scrollIntoView({block:'nearest',inline:'nearest'});
    });
    host.querySelectorAll('[data-remove]').forEach(
      (b) =>
        (b.onclick = () => {
          activeRefs.splice(+b.dataset.remove, 1);
          renderRefs();
          inputState();
        }),
    );
  }
  let inputMotion = null;
  function sizeInput(animate = true) {
    const old = input.getBoundingClientRect().height;
    if (inputMotion) {
      inputMotion.cancel();
      inputMotion = null;
    }
    input.style.height = '36px';
    const css = getComputedStyle(input);
    const max = parseFloat(css.maxHeight) || 132;
    const line = parseFloat(css.lineHeight), padding = parseFloat(css.paddingTop) + parseFloat(css.paddingBottom);
    const lines = Math.max(1, Math.floor((max-padding)/line));
    const h = Math.min(Math.ceil(lines*line+padding), Math.max(36, input.scrollHeight));
    input.style.height = h + 'px';
    input.style.overflowY = input.scrollHeight > h ? 'auto' : 'hidden';
    if (animate && Math.abs(old - h) > 3 && !reducedMotion() && input.animate) {
      inputMotion = input.animate([{ height: old + 'px' }, { height: h + 'px' }], {
        duration: 190,
        easing: 'cubic-bezier(.22,.8,.25,1)',
      });
    }
  }
  function syncSend() {
    const busy = !!chatRequest;
    send.classList.toggle('is-processing', busy);
    if (send.dataset.busy !== String(busy)) {
      send.dataset.busy = String(busy);
      send.innerHTML = sendGlyph(busy);
    }
    send.setAttribute('aria-label', busy ? '停止等待回复' : '发送');
    send.disabled = isJobBusy() || (!busy && !input.value.trim());
  }
  function inputState() {
    sizeInput();
    const error = $('#chatError');
    if (error) {
      error.hidden = true;
      error.textContent = '';
    }
    state.draft = input.value;
    state.draftRefs = activeRefs.slice();
    state.draftContext = state.draft || activeRefs.length ? { ...entryContext } : null;
    syncSend();
  }
  refreshChat = (force = false) => {
    if (activeDialog === 'chat' && $('#input') === input) {
      renderMessages(force);
      syncSend();
    }
  };
  renderMessages(true, true);
  refreshApprovals();
  refreshChatJobs();
  if (window.WeibuQueueUI) {
    explainConnection();
    window.weibuQueueApprovals = refreshApprovals;
    window.WeibuQueueUI.poll(true);
  }
  renderRefs();
  clearInterval(reflectionPoll);
  if (!window.WeibuQueueUI) {
    const updateReflection = () =>
      refreshReflectionHistory().then((changed) => {
        if (changed && activeDialog === 'chat' && $('#input') === input) refreshChatJobs();
      });
    updateReflection();
    reflectionPoll = setInterval(() => {
      if (activeDialog !== 'chat' || $('#input') !== input) {
        clearInterval(reflectionPoll);
        reflectionPoll = null;
        return;
      }
      updateReflection();
    }, 1500);
  }
  requestAnimationFrame(() => {
    const m = $('#messages');
    if (m && activeDialog === 'chat') showChatEnd(m);
  });
  $('#help').setAttribute('aria-controls', 'chatHelp');
  $('#help').onclick = () => {
    help = !help;
    $('#help').setAttribute('aria-expanded', String(help));
    $('#chatHelp').hidden = !help;
  };
  input.oninput = inputState;
  inputState();
  document.querySelectorAll('[data-quick]').forEach(
    (b) =>
      (b.onclick = () => {
        if (+b.dataset.quick === 3) {
          if (chatRequest || isJobBusy()) return;
          closeSheet();
          productFeedback(() => openChat());
          return;
        }
        let prefix = quickActions[+b.dataset.quick][1],
          current = input.value;
        if (!current.trim()) input.value = prefix;
        else if (!current.endsWith(prefix))
          input.value = current.replace(/\s+$/, '') + '\n' + prefix;
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
        inputState();
      }),
  );
  const head = $('#sheet .sheet-head');
  let start = null;
  head.addEventListener('pointerdown', (e) => {
    if (e.pointerType !== 'touch' || e.target.closest('button')) return;
    start = { x: e.clientX, y: e.clientY };
    head.setPointerCapture(e.pointerId);
  });
  head.addEventListener('pointercancel', () => (start = null));
  head.addEventListener('pointerup', (e) => {
    if (start && e.clientY - start.y > 65 && Math.abs(e.clientX - start.x) < 50) closeSheet();
    start = null;
  });
  send.onclick = async () => {
    if (isJobBusy()) return;
    if (chatRequest) return stopWaiting();
    if (!input.value.trim()) return;
    if (activeRefs.length > 30) {
      const error = $('#chatError');
      error.textContent = '一次最多引用 30 个对象，请先移除一些引用。';
      error.hidden = false;
      return;
    }
    const m = {
      text: input.value,
      refs: activeRefs.map(r => ({ ...r })),
      context: { ...entryContext },
      requestId: globalThis.crypto?.randomUUID?.() ||
        'chat-' + Date.now() + '-' + Math.random().toString(36).slice(2),
    };
    // Consume a draft (including its references) only after local outbox acceptance.
    if (window.WeibuQueueUI && !window.WeibuQueueUI.send(m)) return;
    if (!window.WeibuQueueUI && typeof window.weibuChatRespond !== 'function') {
      notify('暂时无法发送，草稿已保留');
      return;
    }
    dismissNotice('approval');
    input.value = '';
    activeRefs = [];
    entryContext = pageContext();
    $('#appendPrompt').hidden = true;
    renderRefs();
    inputState();
    if (!window.WeibuQueueUI) await sendDirect(m);
  };
}
