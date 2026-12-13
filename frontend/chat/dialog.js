let chatReadOnly = false;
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

function chatLayout() {
  return `<div id="chatHelp" class="chat-help" hidden>
    <p>告诉微步你想做的事。需要你确认的提案会列出具体改动。</p>
    <p id="chatHelpConnection" hidden></p>
    <p>想聊某件事时，长按右下角的聊天按钮，选好对象后再点一次。也可以点下面的「引用页面内容」。</p>
    <button class="text-button" data-choose-refs>引用页面内容</button>
    <p>下滑标题或点关闭回到页面。未发送的草稿只在本次打开应用期间保留。</p>
  </div>
  <div id="historyNotice" role="status" hidden></div>
  <div class="messages" id="messages" role="log" aria-label="对话" aria-live="polite">
    <div id="approvalList" hidden></div>
    <div id="chatJobList" hidden></div>
    <div class="chat-empty">
      <img src="@asset(swallow.webp)" alt="">
      <h3>今天想从哪里开始？</h3>
      <p id="chatIntro">记下一件小事，或说说最近在忙什么。</p>
      <button class="text-button" data-choose-refs>${icon('link', 18)}引用页面内容</button>
    </div>
  </div>
  <button id="appendPrompt" class="text-button" hidden></button>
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
    if (config.configured) return;
    intro.textContent = support.textContent = chatReadOnly
      ? '离线体验只保存消息，不会生成 AI 回复。'
      : '消息会先保存。到「生长 → 设置 → AI 连接」配置模型后，微步才会回复。';
    support.hidden = false;
    if (chatReadOnly) window.WeibuQueueUI?.draw();
  } catch {
    // Availability is advisory. A local read failure must not block the composer.
  }
}

function openChat(refs = [], prefill = '', entry = null) {
  const deferPrompt = Boolean(prefill && state.draft.trim() && !state.draft.includes(prefill));
  const mergeRefs = (a, b) => [...new Map([...a, ...b].map(r => [refKey(r), r])).values()];
  let entryContext = state.draft.trim() && state.draftContext
    ? { ...state.draftContext }
    : pageContext();
  if (entry && !deferPrompt) entryContext = { ...pageContext(), entry };
  activeRefs = mergeRefs(state.draftRefs, deferPrompt ? [] : refs);
  if (prefill && !state.draft.trim()) state.draft = prefill;
  help = false;
  openSheet('与微步聊聊', chatLayout(), 'chat');
  const input = $('#input'), send = $('#send');
  input.value = state.draft;
  if (deferPrompt) {
    const append = $('#appendPrompt');
    append.textContent = '添加到草稿 · ' + prefill;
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
    enterSelection();
  });

  const {renderMessages, refreshChatJobs, refreshApprovals, isJobBusy, stopWaiting, sendDirect} =
    createChatHistory(input, syncSend);
  function renderRefs() {
    const host = $('#refs');
    host.innerHTML = activeRefs
      .map(
        (r, i) =>
          `<span class="chip"><svg class="ref-link" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" aria-hidden="true"><path d="M8 7l2-2a3 3 0 0 1 4 4l-2 2M12 13l-2 2a3 3 0 0 1-4-4l2-2m0 3 4-4"/></svg><span class="ref-label" title="${esc(r.label)}">${esc(r.label)}</span><button data-remove="${i}" aria-label="移除引用 ${esc(r.label)}">${chatGlyph('close')}</button></span>`,
      )
      .join('');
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
  function sizeInput() {
    const old = input.getBoundingClientRect().height;
    if (inputMotion) {
      inputMotion.cancel();
      inputMotion = null;
    }
    input.style.height = '36px';
    const max = parseFloat(getComputedStyle(input).maxHeight) || 132;
    const h = Math.min(max, Math.max(36, input.scrollHeight));
    input.style.height = h + 'px';
    input.style.overflowY = input.scrollHeight > h ? 'auto' : 'hidden';
    if (Math.abs(old - h) > 3 && !reducedMotion() && input.animate) {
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
    state.draftContext = state.draft.trim() ? { ...entryContext } : null;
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
    if (m && activeDialog === 'chat') m.scrollTop = m.scrollHeight;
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
    input.value = '';
    activeRefs = [];
    entryContext = pageContext();
    renderRefs();
    inputState();
    if (!window.WeibuQueueUI) await sendDirect(m);
  };
}
