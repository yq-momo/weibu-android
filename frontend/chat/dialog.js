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

// Keep the fabric mask off the message background, attachments and controls.
function inkRun(text) {
  const span = document.createElement('span');
  span.className = 'ink-run';
  span.textContent = text;
  return span;
}

function quickPair(start) {
  const buttons = quickActions.slice(start, start + 2).map(([label], i) =>
    `<button type="button" data-quick="${start+i}">${quickGlyph(start+i)}<span class="ink-run">${label}</span></button>`);
  return `<div class="quick-pair">${buttons.join('')}</div>`;
}

function carrier() {
  return '<img class="carrier" src="@asset(swallow.webp)" alt="">';
}

function chatLayout() {
  return `${chatPanels()}
  <div class="chat-stack">
    <button type="button" id="otherThread" hidden></button>
    <div id="historyNotice" role="status" hidden></div>
    <div class="messages" id="messages" role="log" aria-label="对话" aria-live="polite">
      <div id="approvalList" hidden></div>
      <div id="chatJobList" hidden></div>
      <div class="chat-empty">
        <div class="letter-swallow">${carrier()}</div>
        <h3 id="chatOpening">今天想从哪里开始？</h3>
        <p id="firstExample" hidden>比如「周五去图书馆还书，顺路取快递」</p>
        <p id="chatIntro" hidden></p>
        <button id="connectFromChat" class="text-button" hidden><span class="ink-run">设置 AI 连接</span> ${icon('arrow',16)}</button>
        <button class="text-button" data-choose-refs>${icon('link', 18)}<span class="ink-run">引用页面内容</span></button>
        ${$('#fab').classList.contains('familiar') ? '' : '<span class="hold-hint">也可长按信封，跨页选取</span>'}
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
    <div class="file-row" id="draftFiles" hidden></div>
    ${materialLayout()}
    <p id="chatError" role="alert" hidden></p>
  </div>
  <div class="composer">
    ${canChooseFiles() ? fileChooser() : ''}
    <button id="mindMore" aria-label="摘录文件或只讨论" aria-controls="mindTools" aria-expanded="false">
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M4 12h16 M12 4v16" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>
    </button>
    <textarea id="input" aria-label="输入消息" placeholder="想和微步说些什么？" rows="1"></textarea>
    <button class="send" id="send" aria-label="发送">${sendGlyph()}</button>
  </div>`;
}

function pageContext() {
  return {
    schemaVersion: 1, source: 'business', page,
    ...(trailState ? {view:'progress'} : {}),
    ...(page === 'plan' && !trailState ? { view: planView, viewDate: dateKey(planDay) } : {}),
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
    intro.hidden = false;
    intro.textContent = chatReadOnly ? '离线体验 · 只在本机保存' : '未连接 AI · 可以先记下';
    support.textContent = chatReadOnly
      ? '离线体验只保存消息。\n微步不会回复或更改安排。'
      : '消息先保存，不改安排。\n连上 AI 后再处理。';
    if (chatReadOnly && $('.file-notice small')) $('.file-notice small').textContent='仅保存在本机';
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
  if (!state.draft && !state.draftRefs.length && !state.draftFiles.length && !state.draftContext?.material &&
      state.draftContext?.entry?.via!=='toggle') return null;
  return { text:state.draft, refs:state.draftRefs.slice(), context:state.draftContext,
    files:state.draftFiles.slice() };
}
function restoreDraft(draft) {
  state.draft = draft?.text || '';
  state.draftRefs = draft?.refs.slice() || [];
  state.draftContext = draft?.context || null;
  state.draftFiles = draft?.files?.slice() || [];
}
function parkAndResume(matches) {
  const i = state.parkedDrafts.findIndex(matches);
  const next = i < 0 ? null : state.parkedDrafts.splice(i, 1)[0];
  const draft = currentDraft();
  if (draft) state.parkedDrafts.unshift(draft);
  restoreDraft(next);
}
function draftName(entry) {
  if (entry?.type === 'discuss') return '只讨论';
  if (entry?.type === 'review') return '复盘';
  if (entry?.type === 'correctPreference') return '纠正理解';
  if (entry?.type === 'definePreference') return '补充理解';
  return '普通对话';
}
function openChat(refs = [], prefill = '', entry = null, extend = false, replace = false) {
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
    } else if ((refs.length || replace) && !prefill) parkAndResume(d => !d.context?.entry);
  }
  const deferPrompt = Boolean(prefill && currentDraft());
  const mergeRefs = (a, b) => [...new Map([...a, ...b].map(r => [refKey(r), r])).values()];
  let entryContext = currentDraft() && state.draftContext
    ? { ...state.draftContext }
    : pageContext();
  if (entry && !deferPrompt) entryContext = { ...pageContext(), entry };
  activeRefs = replace ? refs.slice() : mergeRefs(state.draftRefs, deferPrompt ? [] : refs);
  if (prefill && !deferPrompt) state.draft = prefill;
  help = false;
  openSheet(carrier() + '<span>与微步聊聊</span>', chatLayout(), 'chat');
  const input = $('#input'), send = $('#send');
  input.value = state.draft;
  const messages = $('#messages'), headQuote = $('.head-quote');
  const files = attachPicker(input,()=>{ renderMode(); inputState(); },syncSend,()=>entryContext.material);
  const mind = mountMaterial(input, () => entryContext, inputState, files);
  $('#sheet').append($('#mindReview'));
  bindChatPanels();
  const showQuoteTool = () => {
    if (!messages.isConnected || $('#sheet').dataset.panel) return;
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
  const stack = $('.chat-stack'), issue = $('#chatError');
  composerObserver = new ResizeObserver(entries => {
    if (!input.isConnected) return;
    // A file error can arrive just as the keyboard shortens the sheet.
    // Keep it next to the draft, without moving the conversation itself.
    if (!issue.hidden && entries.some(e => e.target === stack || e.target === issue))
      stack.scrollTop = stack.scrollHeight;
    showQuoteTool();
    const css = getComputedStyle(input);
    const next = [input.offsetWidth,css.maxHeight,css.fontSize,css.lineHeight].join('/');
    if (inputMeasure && inputMeasure !== next) sizeInput(false);
    inputMeasure = next;
  });
  composerObserver.observe(stack);
  composerObserver.observe(issue);
  composerObserver.observe(messages);
  composerObserver.observe(input);
  new MutationObserver(showQuoteTool).observe(messages,{childList:true, attributes:true,
    subtree:true, attributeFilter:['hidden']});
  if (deferPrompt) {
    const append = $('#appendPrompt');
    append.textContent = '加入' + draftName(entry) + '草稿 · ' + prefill;
    append.hidden = false;
    append.onclick = () => {
      if (entry && entryContext.material && entry.type!=='discuss') return notify('请先发送或移除摘录');
      const combined = mergeRefs(activeRefs, refs);
      if (combined.length > MAX_REFERENCES) return notify('一次最多引用 30 个对象，请先移除一些引用。');
      activeRefs = combined;
      entryContext = { ...entryContext, ...(entry ? {entry} : {}) };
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
    mode.hidden = (!tag || tag?.type==='discuss') && !waiting;
    $('#sheet').dataset.mode = tag?.type || 'ordinary';
    $('#modeName').textContent = review ? '复盘 · 只读' : draftName(tag);
    exit.hidden = !tag;
    exit.textContent = review ? '退出复盘' : '切换到普通对话';
    swap.hidden = !waiting;
    swap.textContent = waiting ? '换回' + draftName(waiting.context?.entry) + '草稿' : '';
    if (state.parkedDrafts.length > 1) swap.textContent += ' · 另有' + state.parkedDrafts.length + '份';
    $('#chatOpening').textContent = review ? '一起回看，不会改动安排' :
      tag?.type==='discuss' ? '只讨论，不改动记录' : tag ? '哪一点需要重新理解？' :
      activeRefs.length ? '带上这些，一起聊聊' : '今天想从哪里开始？';
    if (!tag && state.draftFiles.length) $('#chatOpening').textContent='想怎么用这份材料？';
    const first = !tag && !state.draftFiles.length && !activeRefs.length && page === 'today' && !tasks().length && !pool.length;
    $('#firstExample').hidden = !first;
    if (first) $('#chatOpening').textContent = '想记下什么？';
    input.placeholder = review ? '想从哪里开始回看？' : state.draftFiles.length ? '说说想让我做什么' : '想和微步说些什么？';
  }
  $('#endEntry').onclick = () => {
    delete entryContext.entry;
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
    files.refresh();
    $('#appendPrompt').hidden = true;
    renderRefs();
    inputState();
  };
  function renderRefs() {
    renderMode();
    referenceStrip($('#refs'),activeRefs,i => {
      activeRefs.splice(i, 1);
      renderRefs();
      inputState();
    });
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
    send.disabled = isJobBusy() || files.busy() || (!busy && !input.value.trim());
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
    if (entryContext.useDraft && (entryContext.originalText !== input.value || entryContext.entry ||
        entryContext.material || state.draftFiles.length)) {
      delete entryContext.useDraft;
      delete entryContext.originalText;
    }
    state.draftContext = state.draft || activeRefs.length || state.draftFiles.length || entryContext.material ||
      entryContext.entry?.via==='toggle' ? { ...entryContext } : null;
    mind.refresh();
    renderMode();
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
  files.refresh();
  $('#messages').addEventListener('mind-draft', ({detail}) => {
    if (chatRequest || isJobBusy() || files.busy()) return;
    if ((detail.proposal || detail.pick) && (input.value.trim() || activeRefs.length || state.draftFiles.length || entryContext.material || entryContext.entry))
      return notify('请先处理当前草稿或退出只读模式');
    if (detail.submit && (!window.WeibuQueueUI || !detail.proposal || chatReadOnly))
      return notify('当前只能查看记录');
    if (detail.ref || detail.refs) {
      const next = mergeRefs(activeRefs,detail.refs || [detail.ref]);
      if (next.length>30) return notify('一次最多引用 30 个对象');
      activeRefs = next;
      renderRefs();
    }
    if (detail.proposal) {
      entryContext.useDraft = detail.proposal;
      entryContext.originalText = detail.text;
    }
    if (detail.text && !input.value.endsWith(detail.text))
      input.value += (input.value.trim() ? '\n' : '') + detail.text;
    inputState();
    if (detail.submit) {
      // Reuse the same outbox, failure recovery, persisted references and
      // independent server verification as a manually submitted message.
      send.click();
      return;
    }
    input.focus();
    input.setSelectionRange(input.value.length,input.value.length);
  });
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
    if (isJobBusy() || files.busy()) return;
    if (chatRequest) return stopWaiting();
    if (!input.value.trim()) return;
    if (activeRefs.length > MAX_REFERENCES) {
      const error = $('#chatError');
      error.textContent = '一次最多引用 30 个对象，请先移除一些引用。';
      error.hidden = false;
      return;
    }
    const m = {
      text: input.value,
      ...(window.WeibuQueueUI ? {conversationId:state.conversationId} : {}),
      refs: activeRefs.map(r => ({ ...r })),
      context: { ...entryContext },
      requestId: globalThis.crypto?.randomUUID?.() ||
        'chat-' + Date.now() + '-' + Math.random().toString(36).slice(2),
    };
    delete m.context.originalText;
    if (m.context.material && state.draftFiles.length) return notify('请分开发送原件和摘录');
    // Consume a draft (including its references) only after local outbox acceptance.
    if (window.WeibuQueueUI && !window.WeibuQueueUI.send(m,state.draftFiles)) return;
    if (!window.WeibuQueueUI && typeof window.weibuChatRespond !== 'function') {
      notify('暂时无法发送，草稿已保留');
      return;
    }
    dismissNotice('approval');
    input.value = '';
    activeRefs = [];
    state.draftFiles = [];
    files.refresh();
    entryContext = pageContext();
    mind.reset();
    $('#appendPrompt').hidden = true;
    renderRefs();
    inputState();
    if (!window.WeibuQueueUI) await sendDirect(m);
  };
}
