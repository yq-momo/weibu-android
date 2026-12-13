/* Business chat only. Raw input and replies are durable server facts; local outbox is a fallback for loopback failure. */
(() => {
  if (!window.weibuData) return; // An unsupported browser leaves the startup notice in place.
  const MAX_MESSAGE_CODEPOINTS = 16000;
  const prefix = 'weibu-pending-chat-v1:';
  let history = [],
    pending = [],
    flushing = false,
    polling = null,
    historyOffline = false,
    outboxBlocked = false,
    lastSignature = '',
    lastToast = new Map(),
    localBusy = null;

  const glyph = (kind) =>
    `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${kind === 'wait' ? '<circle cx="10" cy="10" r="7"/><path d="M10 6v4l3 2"/>' : kind === 'run' ? '<path d="M10 3a7 7 0 1 1-7 7"/>' : '<path d="m6 6 8 8m0-8-8 8"/>'}</svg>`;
  function store(m) {
    const v = JSON.stringify(m);
    try {
      if (window.WeibuPendingChat) return window.WeibuPendingChat.put(m.requestId, v) === true;
      localStorage.setItem(prefix + m.requestId, v);
      return true;
    } catch {
      return false;
    }
  }
  function remove(id) {
    try {
      if (window.WeibuPendingChat) return window.WeibuPendingChat.remove(id) === true;
      localStorage.removeItem(prefix + id);
      return true;
    } catch {
      return false;
    }
  }
  function load() {
    try {
      let a = window.WeibuPendingChat
        ? JSON.parse(window.WeibuPendingChat.list())
        : Object.keys(localStorage)
            .filter((k) => k.startsWith(prefix))
            .map((k) => localStorage.getItem(k));
      pending = a
        .map((v) => {
          try {
            return JSON.parse(v);
          } catch {
            return null;
          }
        })
        .filter((m) => m && typeof m.text === 'string' && typeof m.requestId === 'string')
        .sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0));
    } catch {}
  }
  async function json(path, p) {
    const r = await fetch(
      path,
      p === undefined
        ? {}
        : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(p),
          },
    );
    const v = await r.json();
    if (!r.ok) throw Error(v.error || '请求失败');
    return v;
  }
  function toast(reason) {
    const el = $('#toast');
    if (!el) return;
    el.classList.add('wb-queue-toast');
    notify(reason);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.classList.remove('on', 'wb-queue-toast');
    }, 1000);
  }
  // History retains stable identities, not a frozen copy of the original labels.
  // Use current locally known names and fall back to the kind when the object is absent.
  function referenceText(ref) {
    if (ref.label) return ref.label;
    const raw = businessSnapshot?.raw || {};
    const [items, kind] = {
      action: [raw.actions, '行动'], item: [raw.tasks ?? raw.items, '事项'],
      calendar: [raw.schedules, '日程'], knowledge: [raw.preferences, '个人认知'],
    }[ref.type] || [[], '引用对象'];
    if (ref.type === 'day') return ref.date || '当日安排';
    if (ref.type === 'period') return [ref.startDate, ref.endDate].filter(Boolean).join(' 至 ') || '一段时间';
    const item = items?.find(entry => String(entry.id) === String(ref.id));
    return item?.title || kind;
  }
  function deliveryLabel(m, waitingForSetup) {
    if (m.local) return '已存本机，等待提交';
    if (m.status === 'running') return '正在处理';
    if (m.error && m.errorCode !== 'unconfigured') return m.error;
    if (chatReadOnly) return '已保存 · 离线体验不会回复';
    if (waitingForSetup) return '已保存，等待配置 AI';
    return m.status === 'retry' ? '已保存，等待重试' : '已保存，等待处理';
  }
  const viewing = new Set();
  function markVisible() {
    const host = $('#messages');
    if (!host || activeDialog !== 'chat' || document.hidden) return;
    const bounds = host.getBoundingClientRect();
    const entries = [];
    const replies = new Map([...host.querySelectorAll('[data-queue-reply]')].map(node => [node.dataset.queueReply, node]));
    for (const m of history) {
      if (!m.unread || viewing.has(m.jobId)) continue;
      const node = replies.get(m.jobId);
      if (node) {
        const b = node.getBoundingClientRect();
        if (b.bottom > bounds.top && b.top < bounds.bottom)
          entries.push({ jobId: m.jobId, replyVersion: m.replyVersion });
      }
    }
    if (entries.length) {
      entries.forEach(m => viewing.add(m.jobId));
      json('/api/chat-seen', { entries })
        .then(() => {
          for (const x of entries) {
            const m = history.find((y) => y.jobId === x.jobId && y.replyVersion === x.replyVersion);
            if (m) m.unread = false;
          }
          updateFab();
        })
        .catch(() => {})
        .finally(() => entries.forEach(m => viewing.delete(m.jobId)));
    }
  }
  function updateFab() {
    const fab = $('#fab');
    if (fab)
      fab.classList.toggle('wb-unread', activeDialog !== 'chat' && history.some((m) => m.unread));
  }
  function draw(force = false) {
    updateFab();
    const host = $('#messages');
    if (!host || activeDialog !== 'chat') return;
    const notice = $('#historyNotice');
    if (notice) {
      notice.hidden = !historyOffline && !outboxBlocked;
      notice.textContent = outboxBlocked ? '有消息暂时无法提交，已保留在本机。'
        : historyOffline ? '暂时无法刷新对话，正在重试。' : '';
    }
    const confirmed = new Set(history.map((x) => x.requestId));
    const all = [
      ...history,
      ...pending
        .filter((x) => !confirmed.has(x.requestId) && !x.cancelled)
        .map((x) => ({ ...x, status: 'queued', local: true })),
    ];
    const signature = JSON.stringify([businessSnapshot?.revision, chatReadOnly, all.map(({ unread, ...m }) => m)]);
    if (!force && signature === lastSignature && host.querySelector('[data-queue-message]')) {
      markVisible();
      return;
    }
    lastSignature = signature;
    const near = host.scrollHeight - host.scrollTop - host.clientHeight < 85;
    const oldTop = host.scrollTop;
    host.querySelectorAll('[data-queue-message]').forEach((n) => n.remove());
    const anchor = $('#approvalList');
    // The worker marks only the head of this FIFO as unconfigured. Later
    // rows in server history already have durable receipts, too.
    const waitingForSetup = history.some(m => m.errorCode === 'unconfigured' && !m.hasReply);
    for (const m of all) {
      const user = document.createElement('div');
      user.className = 'msg user';
      user.dataset.queueMessage = '1';
      user.textContent = m.reflectionTrigger === 'auto' ? '微步 · 七天自省' : m.text;
      if (m.refs?.length) {
        const quote = document.createElement('small');
        quote.className = 'message-quote';
        const labels = m.refs.map(referenceText);
        quote.textContent = taskShort(labels.join(' · '), 70);
        quote.title = labels.join(' · ');
        user.prepend(quote);
      }
      host.insertBefore(user, anchor);
      if (['queued', 'retry', 'running'].includes(m.status) && !m.approval) {
        const status = document.createElement('div');
        status.dataset.queueMessage = '1';
        status.className = 'queue-status' + (m.status === 'running' ? ' processing' : '');
        const label = deliveryLabel(m, waitingForSetup);
        status.setAttribute('aria-label', label);
        status.innerHTML = glyph(m.status === 'running' ? 'run' : 'wait');
        status.append(document.createTextNode(label));
        if (m.status !== 'running') {
          const cancel = document.createElement('button');
          cancel.type = 'button';
          cancel.setAttribute('aria-label', '取消发送');
          cancel.innerHTML = glyph('cancel');
          cancel.onclick = async () => {
            cancel.disabled = true;
            try {
              if (m.local) {
                if (localBusy === m.requestId) {
                  toast('正在提交，请稍后再试');
                  await poll();
                  return;
                }
                if (!store({ ...m, cancelled: true })) throw Error('无法取消本地消息');
                load();
              } else await json('/api/chat-jobs', { id: m.jobId, action: 'cancel' });
              await poll();
              draw(true);
            } catch {
              toast('未能确认取消，请查看最新状态');
              await poll();
            } finally {
              cancel.disabled = false;
            }
          };
          status.append(cancel);
        }
        host.insertBefore(status, anchor);
      }
      if (m.reply) {
        const reply = document.createElement('div');
        reply.dataset.queueMessage = '1';
        reply.dataset.queueReply = m.jobId;
        reply.className = 'msg assistant';
        reply.setAttribute('aria-label', 'AI 回复');
        reply.textContent = m.reply;
        host.insertBefore(reply, anchor);
      }
    }
    if (force || near) host.scrollTop = host.scrollHeight;
    else host.scrollTop = oldTop;
    host.onscroll = markVisible;
    requestAnimationFrame(markVisible);
  }
  async function flush() {
    if (flushing) return;
    flushing = true;
    try {
      load();
      outboxBlocked = false;
      while (pending.length) {
        const m = pending[0];
        localBusy = m.requestId;
        try {
          const r = await json(m.cancelled ? '/api/chat-cancel-outbox' : '/api/chat-submit', {
            text: m.text,
            requestId: m.requestId,
            refs: m.refs,
            context: m.context,
          });
          if (!r.persisted) { outboxBlocked = true; break; }
          if (!m.cancelled && !r.configured && !r.productFeedback) {
            lastToast.set(r.jobId, 'unconfigured');
            if (!chatReadOnly) toast('尚未配置 AI');
          }
          if (!remove(m.requestId)) break;
          load();
        } catch {
          outboxBlocked = true;
          break;
        } finally {
          localBusy = null;
        }
      }
    } finally {
      flushing = false;
    }
  }
  function poll(force = false) {
    if (polling) return polling;
    polling = refreshQueue(force).finally(() => { polling = null; });
    return polling;
  }
  async function refreshQueue(force) {
    try {
      await flush();
      const data = await json('/api/chat-history');
      historyOffline = false;
      history = data.messages;
      for (const m of history) {
        if (m.error && m.errorCode !== 'stale' && lastToast.get(m.jobId) !== m.errorCode) {
          lastToast.set(m.jobId, m.errorCode);
          // Reopening the app is not a new failed send. The conversation
          // already explains the unconfigured or offline state inline.
          if (!document.hidden && m.errorCode !== 'unconfigured') toast(m.error);
        } else if (!m.error) lastToast.delete(m.jobId);
      }
      draw(force);
      if (typeof window.weibuQueueApprovals === 'function' && activeDialog === 'chat')
        window.weibuQueueApprovals();
      if (!businessBusy && businessSnapshot && data.revision !== businessSnapshot.revision)
        await refreshBusiness(true);
    } catch {
      historyOffline = true;
      draw(force);
    }
  }
  window.WeibuQueueUI = {
    draw,
    poll,
    send(m) {
      const count = Array.from(m.text).length,
        error = $('#chatError');
      if (count > MAX_MESSAGE_CODEPOINTS) {
        if (error) {
          error.textContent = `原话共 ${count} 个字符，最多支持 ${MAX_MESSAGE_CODEPOINTS} 个。请删减后重试。`;
          error.hidden = false;
        }
        return false;
      }
      if (error) {
        error.hidden = true;
        error.textContent = '';
      }
      m.createdAt = Date.now();
      m.context.sentAt = new Date(m.createdAt).toISOString();
      if (new TextEncoder().encode(JSON.stringify(m)).length > 200000) {
        if (error) {
          error.textContent = '内容和引用过长，请减少引用后再试。';
          error.hidden = false;
        }
        return false;
      }
      if (!store(m)) {
        toast('本机保存失败');
        return false;
      }
      load();
      draw(true);
      const known = history.find((x) => x.error && x.errorCode !== 'stale');
      if (known && !(chatReadOnly && known.errorCode === 'unconfigured')) toast(known.error);
      flush().then(() => poll());
      return true;
    },
  };
  load();
  poll();
  setInterval(() => { if (!document.hidden) poll(); }, 1200);
  window.addEventListener('online', () => poll());
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) poll();
  });
})();
