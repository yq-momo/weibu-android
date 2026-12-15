/* Business chat only. Raw input and replies are durable server facts; local outbox is a fallback for loopback failure. */
(() => {
  if (!window.weibuData) return; // An unsupported browser leaves the startup notice in place.
  const MAX_MESSAGE_CODEPOINTS = 16000;
  const prefix = 'weibu-pending-chat-v1:';
  state.conversationId = lastConversation();
  let catalog = [], blockedConversation = null, requested = false;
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
  async function json(path, p, headers) {
    const r = await fetch(
      path,
      p === undefined
        ? {headers}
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
    const group = ref.type==='action' && item && sameTitleGroup(item,raw);
    return group ? group+' · '+item.title : item?.title || kind;
  }
  function deliveryLabel(m, waitingForSetup) {
    if (m.local) return '已存本机，等待提交';
    if (m.status === 'running') return '正在处理';
    if (m.attachments && ['request_rejected','response_format'].includes(m.errorCode))
      return '已保存，未能处理。请核对模型与接口是否支持此附件，或取消后重发。';
    if (m.error && m.errorCode !== 'unconfigured')
      return m.errorCode === 'stale' ? m.error :
        (m.status === 'retry' ? '已保存，等待重试' : '消息已保存') + ' · ' + m.error;
    if (chatReadOnly) return '已保存消息 · 离线体验不会处理';
    if (waitingForSetup) return '已保存，等待配置 AI';
    return m.status === 'retry' ? '已保存，等待重试' : '已保存，等待处理';
  }
  function receiptLabel(m) {
    if (m.local || m.status !== 'succeeded' || !Array.isArray(m.appliedKinds)) return '';
    const kinds = new Set(m.appliedKinds);
    const labels = [
      ['事项','item','stage'], ['行动','action'], ['规划','day','unit','membership','direction'],
      ['日程','calendar'], ['个人认知','knowledge'], ['规则','rule'], ['设置','setting'],
    ].filter(([, ...keys]) => keys.some(key => kinds.has(key))).map(([name]) => name);
    return labels.length ? '已写入 · ' + labels.join('、') : '';
  }
  function printReceipt(label) {
    const note = document.createElement('div');
    note.dataset.queueMessage = '1';
    note.className = 'business-receipt';
    note.setAttribute('role','status');
    note.innerHTML = icon('check',16);
    note.append(document.createTextNode(label));
    return note;
  }
  function waitingBoat() {
    const toy = document.createElement('button');
    toy.type = 'button';
    toy.className = 'queue-wave';
    toy.setAttribute('aria-label','拨动纸船');
    toy.innerHTML = '<svg viewBox="0 0 42 28" aria-hidden="true"><g><path d="m8 10 8 2 5-7 5 7 8-2-5 10H13Z"/><path d="m14 12 7 2 7-2M13 20l8-6 8 6"/></g><path d="M4 22h34m-29 3h9m9 0h6"/></svg>';
    toy.onclick = () => {
      if (reducedMotion() || !toy.animate) return;
      toy.getAnimations?.().forEach(a => a.cancel());
      toy.animate([{transform:'none'}, {transform:'translateY(-9px) rotate(17deg)',offset:.29},
        {transform:'translateY(1px) rotate(-6deg)',offset:.68}, {transform:'none'}],
        {duration:680,easing:'ease-out'});
      const wake = toy.querySelector('svg > path');
      wake?.getAnimations?.().forEach(a => a.cancel());
      wake?.animate?.([{transform:'scaleX(1)'}, {transform:'scaleX(1.7)',opacity:.2,offset:.45},
        {transform:'scaleX(1)',opacity:1}], {duration:870,easing:'ease-out'});
    };
    return toy;
  }
  let dayFormat, dayZone;
  function dayDivider(at, zone) {
    const date = new Date(at);
    if (!Number.isFinite(date.getTime())) return '';
    try {
      if (!dayFormat || dayZone !== zone) {
        dayFormat = new Intl.DateTimeFormat('zh-CN', {
          year:'numeric', month:'long', day:'numeric', timeZone:zone,
        });
        dayZone = zone;
      }
      return dayFormat.format(date);
    } catch { return ''; }
  }
  const viewing = new Set();
  function markVisible() {
    const room = state.conversationId;
    const host = $('#messages');
    if (!host || activeDialog !== 'chat' || document.hidden || $('#sheet').dataset.panel) return;
    const bounds = host.getBoundingClientRect();
    const entries = [];
    const replies = new Map([...host.querySelectorAll('[data-queue-reply]')].map(node => [node.dataset.queueReply, node]));
    for (const m of history) {
      if (!sameConversation(m) || !m.unread || viewing.has(m.jobId)) continue;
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
          if (state.conversationId !== room) return;
          const current = catalog.find(t=>t.id===room);
          if (current) current.unread=history.filter(m=>m.unread && sameConversation(m)).length;
          updateFab();
        })
        .catch(() => {})
        .finally(() => entries.forEach(m => viewing.delete(m.jobId)));
    }
  }
  function updateFab() {
    const fab = $('#fab');
    if (fab) {
      fab.classList.toggle('wb-unread', activeDialog !== 'chat' && (history.some((m) => m.unread) || catalog.some(t=>t.unread)));
      if (!selection) fab.setAttribute('aria-label',chatButtonLabel(fab));
    }
  }
  function shelf() {
    drawConversations(catalog,pending,blockedConversation);
  }
  // Polling can receive the reply before the companion business snapshot.
  // Reuse the exact node for unchanged messages. Keep focus and open details,
  // but refresh references and draft controls when the business revision changes.
  function messageRow(existing, key, stamp, build) {
    const previous = existing.get(key);
    if (previous && previous.viewStamp === stamp) return previous;
    const node = build();
    node.messageKey = key;
    node.viewStamp = stamp;
    if (previous && previous.replyStamp === node.replyStamp) {
      const old = previous.querySelectorAll('details');
      node.querySelectorAll('details').forEach((d, i) => {
        if (old[i] && old[i].querySelector('summary')?.textContent === d.querySelector('summary')?.textContent)
          d.open = old[i].open;
      });
    }
    return node;
  }
  function placeMessages(host, rows, old) {
    const current = new Set(rows);
    old.forEach(node => { if (!current.has(node)) node.remove(); });
    let cursor = host.querySelector('[data-queue-message]') || $('#approvalList');
    for (const node of rows) {
      if (node === cursor) cursor = node.nextSibling;
      else host.insertBefore(node, cursor);
    }
  }
  function draw(force = false) {
    updateFab();
    const host = $('#messages');
    if (!host || activeDialog !== 'chat') return;
    shelf();
    const notice = $('#historyNotice');
    if (notice) {
      notice.hidden = !historyOffline && !outboxBlocked;
      notice.textContent = outboxBlocked ? '有消息暂时无法提交，已保留在本机。'
        : historyOffline ? '暂时无法刷新对话，正在重试。' : '';
    }
    const confirmed = new Set(history.map((x) => x.requestId));
    const all = [
      ...history.filter(sameConversation),
      ...pending
        .filter((x) => sameConversation(x) && !confirmed.has(x.requestId) && !x.cancelled)
        .map((x) => ({ ...x, status: 'queued', local: true })),
    ];
    const configure = $('#connectFromChat');
    const canConfigure = !!configure && !configure.hidden && !chatReadOnly;
    const context = [state.conversationId, businessSnapshot?.revision, businessSnapshot?.today, chatReadOnly];
    const signature = JSON.stringify([context, canConfigure, catalog.some(t=>t.setup), all.map(({ unread, ...m }) => m)]);
    if (!force && signature === lastSignature && host.querySelector('[data-queue-message]')) {
      markVisible();
      return;
    }
    lastSignature = signature;
    const near = host.scrollHeight - host.scrollTop - host.clientHeight < 85;
    const oldTop = host.scrollTop;
    const old = [...host.querySelectorAll('[data-queue-message]')];
    const existing = new Map(old.map(n => [n.messageKey,n]));
    const rows = [];
    // The worker marks only the head of this FIFO as unconfigured. Later
    // rows in server history already have durable receipts, too.
    const waitingForSetup = catalog.some(t=>t.setup) || history.some(m => m.errorCode === 'unconfigured' && !m.hasReply);
    let prevDate = '';
    for (const m of all) {
      const at = m.recordedAt || m.createdAt;
      const date = at && dayDivider(at, businessSnapshot?.raw.timeZone || 'Asia/Shanghai');
      if (date && date !== prevDate) {
        const day = document.createElement('time');
        day.className = 'chat-date';
        day.dataset.queueMessage = '1';
        day.textContent = date;
        rows.push(day);
        prevDate = date;
      }
      const id = m.jobId || 'pending-'+m.requestId;
      const userStamp = JSON.stringify([m.refs?.length ? context : null, m.reflectionTrigger, m.attachments, m.text, m.refs, m.material || m.context?.material]);
      rows.push(messageRow(existing, 'user-'+id, userStamp, () => {
        const user = document.createElement('div');
        user.className = 'msg user';
        user.dataset.queueMessage = '1';
        user.append(inkRun(m.reflectionTrigger === 'auto' ? '微步 · 七天自省' : m.text));
        if (m.refs?.length) {
          const quote = document.createElement('small');
          quote.className = 'message-quote';
          const labels = m.refs.map(referenceText);
          quote.textContent = taskShort(labels.join(' · '), 70);
          quote.title = labels.join(' · ');
          user.prepend(quote);
        }
        const source = m.material || m.context?.material;
        if (source) {
          const details = document.createElement('details'), summary = document.createElement('summary');
          summary.textContent = (materialKinds[source.kind] || '资料')+'摘录';
          details.className = 'mind-source';
          details.append(summary,document.createTextNode(source.text));
          user.append(details);
        }
        if (m.attachments?.length) user.prepend(receivedFiles(m.attachments));
        return user;
      }));
      if (['queued', 'retry', 'running'].includes(m.status) && !m.approval) {
        const status = document.createElement('div');
        status.dataset.queueMessage = '1';
        if (m.jobId) status.dataset.waitingJob = m.jobId;
        status.className = 'queue-status' + (m.status === 'running' ? ' processing' : '');
        status.dataset.phase = m.local ? 'local' : m.status;
        if (m.error && !['unconfigured','stale'].includes(m.errorCode)) status.classList.add('interrupted');
        const label = deliveryLabel(m, waitingForSetup);
        status.setAttribute('aria-label', label);
        if (m.status === 'running') status.append(waitingBoat());
        else status.innerHTML = glyph('wait');
        if (canConfigure && waitingForSetup && !m.local && m.status !== 'running' &&
            (!m.error || m.errorCode === 'unconfigured')) {
          const connect = document.createElement('button');
          connect.type = 'button';
          connect.className = 'queue-connect';
          connect.setAttribute('aria-label', label + '，打开连接设置');
          connect.textContent = label;
          connect.insertAdjacentHTML('beforeend',icon('arrow',15));
          connect.onclick = () => configure.click();
          status.append(connect);
        } else status.append(document.createTextNode(label));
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
        rows.push(status);
      }
      if (m.reply) {
        const receipt = m.receipt;
        const latest = m===all[all.length-1];
        // Any proposed draft depends on the current business revision, even without a task card.
        const dependent = receipt?.cards?.length || receipt?.relief || receipt?.pickOne ||
          Object.values(receipt || {}).some(entry=>entry?.draft);
        const version = JSON.stringify([m.replyVersion,m.status,m.reply,m.approval,m.receipt,m.appliedKinds]);
        const stamp = JSON.stringify([version,dependent ? [context,latest] : null,mindControls()?.assistant]);
        rows.push(messageRow(existing, 'reply-'+id, stamp, () => {
          const reply = document.createElement('div');
          reply.dataset.queueMessage = '1';
          reply.dataset.queueReply = m.jobId;
          reply.className = 'msg assistant';
          const notice = m.approval || m.status === 'cancelled';
          reply.setAttribute('aria-label', notice ? '提案状态' : 'AI 回复');
          reply.classList.toggle('proposal-notice',Boolean(notice));
          if (!notice && (receipt || (mindControls()?.assistant && mindControls().assistant.effort!=='classic')) && m.status === 'succeeded') {
            renderMindReply(reply,{...m,latest});
          } else {
            const prose = inkRun(m.reply);
            reply.append(prose);
            // Keep the gateway's no-op suffix in its message, visually distinct
            // from the applied-kinds receipt that only the change log can earn.
            const suffix = '（系统回执：本次未修改业务数据。）';
            if (!notice && m.status === 'succeeded' && !m.appliedKinds?.length &&
                m.reply.endsWith('\n'+suffix)) {
              prose.textContent = m.reply.slice(0,-suffix.length-1);
              const aside = document.createElement('small');
              aside.className = 'no-change';
              aside.textContent = suffix;
              reply.append(aside);
            }
          }
          reply.replyStamp = version;
          return reply;
        }));
      }
      const receipt = receiptLabel(m);
      if (receipt) rows.push(printReceipt(receipt));
    }
    placeMessages(host,rows,old);
    reconcileDelivery(host);
    if (force || near) showChatEnd(host);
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
          const payload = outboxRequest(m);
          const route = payload.attachments
            ? (m.cancelled ? '/api/chat-parcel-cancel' : '/api/chat-parcel')
            : (m.cancelled ? '/api/chat-cancel-outbox' : '/api/chat-submit');
          const r = await json(route,payload);
          if (!r.persisted) { outboxBlocked = true; break; }
          if (!m.cancelled && !r.configured && !r.productFeedback) {
            lastToast.set(r.jobId, 'unconfigured');
            if (!chatReadOnly && activeDialog !== 'chat') toast('尚未配置 AI');
          }
          if (!remove(m.requestId)) break;
          if (m.parts) discardFileParts(m.requestId);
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
    if (polling) {
      if (force) requested = true;
      return polling;
    }
    polling = (async () => {
      do {
        requested = false;
        await refreshQueue(force);
        force = true;
      } while (requested);
    })().finally(() => { polling = null; });
    return polling;
  }
  async function refreshQueue(force) {
    try {
      await flush();
      const room = state.conversationId;
      const data = await json('/api/chat-history',undefined,
        {'X-Weibu-Conversation':encodeURIComponent(room)});
      if (state.conversationId !== room) { requested=true; return; }
      catalog=data.threads || [];
      blockedConversation=data.blockingThread || null;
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
    shelf,
    send(m,files = []) {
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
      if (files.length) {
        if (/^\s*(?:关于微步[，,]\s*我想反馈|关于微步[，,]\s*反馈|微步使用建议|微步产品反馈)/.test(m.text) ||
            m.context.entry?.type==='product_feedback') {
          error.textContent='使用建议只保存文字，请先移除附件。';
          error.hidden=false;
          return false;
        }
        m.attachments=files.map(({name,type,size})=>({name,type,size}));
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
      if (!storeFileParts(m,files) || !store(m)) {
        if (files.length) discardFileParts(m.requestId);
        if (files.length && error) {
          error.textContent = '本机空间不足或无法保存附件。消息尚未发送，草稿仍在。';
          error.hidden = false;
        } else toast('本机保存失败');
        return false;
      }
      load();
      draw(true);
      const known = history.find((x) => sameConversation(x) && x.error && x.errorCode !== 'stale');
      if (known && known.errorCode !== 'unconfigured') toast(known.error);
      flush().then(() => poll(true));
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
