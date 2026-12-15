// The full app reads durable history through WeibuQueueUI. A host embedding
// render_source() may provide just weibuChatRespond. Keep its job reconciliation,
// retry and streaming state here so the composer works through either boundary.
let reflectionPoll = null,
  reflectionReadEpoch = 0;
async function refreshReflectionHistory() {
  if (activeDialog !== 'chat') return;
  if (window.WeibuQueueUI) {
    await window.WeibuQueueUI.poll(true);
    return false;
  }
  const host = $('#messages'),
    epoch = ++reflectionReadEpoch;
  try {
    const res = await fetch('/api/reflections');
    if (!res.ok) return;
    const out = await res.json();
    if (epoch !== reflectionReadEpoch || host !== $('#messages') || activeDialog !== 'chat') return;
    let changed = false;
    for (const r of [...out.records].reverse()) {
      let m = state.messages.find((x) => x.jobId === r.id);
      if (!m) {
        if (r.status === 'cancelled') continue;
        m = {
          text: r.trigger === 'auto' ? '微步 · 七天自省' : r.text,
          refs: [],
          persisted: true,
          jobId: r.id,
          reflection: true,
        };
        state.messages.push(m);
        changed = true;
      }
      const reply = r.status === 'succeeded' ? r.reply : null,
        status =
          r.status === 'succeeded'
            ? null
            : r.status === 'cancelled'
              ? '已取消反思。'
              : !out.configured
                ? '反思请求已保存，等待 AI 连接。'
                : r.status === 'retry'
                  ? '反思尚未完成，可从待处理消息重试。'
                  : '微步正在自省…';
      if (m.reply !== reply || m.statusText !== status) {
        m.reply = reply;
        m.statusText = status;
        changed = true;
      }
    }
    if (changed) {
      refreshChat?.(true);
      if (!chatRequest && !businessBusy) await refreshBusiness();
    }
    return changed;
  } catch (e) {
    /* Older backend or temporary failure: do not invent reflection state. */
  }
}

function createChatHistory(input, syncSend) {
  const messageNodes = new Map();
  let scrollMotion = null;
  let jobEpoch = 0;
  let jobBusy = false;
  const refreshApprovals = createApprovalPanel(() => jobBusy);
  async function refreshChatJobs() {
    if (window.WeibuQueueUI || !input.isConnected) return;
    const host = $('#chatJobList');
    if (!host || activeDialog !== 'chat') return;
    const epoch = ++jobEpoch;
    try {
      const res = await fetch('/api/chat-jobs');
      if (!res.ok) throw Error('读取失败');
      const data = await res.json();
      if (epoch !== jobEpoch || host !== $('#chatJobList')) return;
      host.textContent = '';
      host.hidden = !data.jobs.length;
      if (data.jobs.length) {
        const h = document.createElement('p');
        h.className = 'msg assistant system';
        h.textContent = '待处理消息（原话已保存）';
        host.append(h);
      }
      for (const j of data.jobs) {
        const card = document.createElement('section');
        card.className = 'msg assistant system';
        card.style.cssText =
          'max-width:100%;white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0;';
        const raw = document.createElement('p');
        raw.textContent = j.input;
        card.append(raw);
        const status = document.createElement('p');
        status.setAttribute('role', 'status');
        status.textContent = !j.retryable
          ? '服务端仍在处理，可稍后刷新。'
          : !data.configured
            ? 'AI 尚未配置，配置后可重试。'
            : j.status === 'queued'
              ? '等待 AI 处理'
              : '上次处理未完成，可重试原话。';
        card.append(status);
        const controls = document.createElement('div');
        controls.className = 'quick-actions';
        for (const [action, label] of j.retryable
          ? [
              ['retry', '重试原话'],
              ['cancel', '不再处理'],
            ]
          : [['refresh', '刷新状态']]) {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.textContent = label;
          btn.disabled = action === 'retry' && !data.configured;
          btn.onclick = async () => {
            if (jobBusy || chatRequest || businessBusy) return;
            if (action === 'refresh') {
              await refreshChatJobs();
              await refreshApprovals();
              await refreshBusiness();
              return;
            }
            jobBusy = true;
            syncSend();
            const buttons = [...controls.querySelectorAll('button')];
            buttons.forEach((b) => (b.disabled = true));
            status.textContent = action === 'retry' ? '正在处理原话…' : '正在取消…';
            try {
              const r = await fetch('/api/chat-jobs', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id: j.id, action }),
              });
              const out = await r.json();
              if (!r.ok) throw Error(out.error || '处理未完成');
              if (out.jobStatus === 'succeeded') {
                let m = state.messages.find(
                  (m) => m.jobId === j.id || (j.requestId && m.requestId === j.requestId),
                );
                if (!m) {
                  m = { text: j.input, refs: [], persisted: true, jobId: j.id };
                  state.messages.push(m);
                }
                m.jobId = j.id;
                m.persisted = true;
                m.reply = out.text;
                m.unconfirmed = false;
                delete m.statusText;
                refreshChat?.(true);
              } else if (out.jobStatus === 'cancelled') {
                const m = state.messages.find(
                  (m) => m.jobId === j.id || (j.requestId && m.requestId === j.requestId),
                );
                if (m) {
                  m.jobId = j.id;
                  m.persisted = true;
                  m.unconfirmed = false;
                  m.reply = '已停止处理，原话仍保留。';
                  delete m.statusText;
                  refreshChat?.();
                }
                notify('已停止处理，原话仍保留');
              }
              await refreshBusiness();
              await refreshApprovals();
              await refreshChatJobs();
            } catch (e) {
              notify('原话仍保留，处理未完成');
              await refreshChatJobs();
              await refreshApprovals();
            } finally {
              jobBusy = false;
              syncSend();
            }
          };
          controls.append(btn);
        }
        card.append(controls);
        host.append(card);
      }
    } catch (e) {
      if (epoch === jobEpoch && host === $('#chatJobList')) {
        host.hidden = false;
        host.textContent = '未能读取待处理消息，请关闭对话后重试。';
      }
    }
  }

  function enterNode(node) {
    if (!reducedMotion() && node.animate)
      node.animate(
        [
          { opacity: 0, transform: 'translateY(9px)' },
          { opacity: 1, transform: 'translateY(0)' },
        ],
        { duration: 310, easing: 'cubic-bezier(.22,.8,.25,1)' },
      );
  }
  function renderMessages(force = false, initial = false) {
    if (window.WeibuQueueUI) {
      window.WeibuQueueUI.draw(force);
      return;
    }
    let el = $('#messages');
    if (!el || activeDialog !== 'chat') return;
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < 85;
    let appended = false;
    state.messages.forEach((m, i) => {
      let busy = chatRequest?.message === m,
        n = messageNodes.get(m);
      if (!n) {
        let user = document.createElement('div');
        user.className = 'msg user';
        user.innerHTML = (m.refs || []).length ? `<small class="message-quote">${m.refs.map((r) => esc(r.label)).join(' · ')}</small>` : '';
        user.append(inkRun(m.text));
        let response = document.createElement('div');
        response.className = 'response';
        const anchor = $('#approvalList');
        el.insertBefore(user, anchor);
        el.insertBefore(response, anchor);
        n = { user, response, status: null, reply: null, system: null };
        messageNodes.set(m, n);
        appended = true;
        if (!initial && (!force || i === state.messages.length - 1)) enterNode(user);
      }
      if (busy) {
        if (!n.status) {
          n.status = document.createElement('div');
          n.status.className = 'live-status';
          n.status.setAttribute('role', 'status');
          n.status.innerHTML = '<span class="spinner" aria-hidden="true"></span><span></span>';
          n.response.prepend(n.status);
          if (!initial) enterNode(n.status);
        }
        let label = n.status.lastElementChild;
        if (label.textContent !== chatRequest.status) label.textContent = chatRequest.status;
      } else if (n.status) {
        n.status.remove();
        n.status = null;
      }
      const reply = busy ? chatRequest.partial : m.reply;
      if (reply) {
        if (!n.reply) {
          n.reply = document.createElement('div');
          n.reply.className = 'msg assistant';
          n.reply.setAttribute('aria-label', 'AI 回复');
          n.reply.append(inkRun(''));
          n.response.append(n.reply);
          if (!initial) enterNode(n.reply);
        }
        if (n.reply.textContent !== reply) n.reply.firstChild.textContent = reply;
      } else if (n.reply) {
        n.reply.remove();
        n.reply = null;
      }
      const system = busy
        ? ''
        : m.statusText ||
          (!m.reply ? (m.persisted ? '已保存，待 AI 处理。' : '当前会话暂存，未写入本地。') : '');
      if (system) {
        if (!n.system) {
          n.system = document.createElement('div');
          n.system.className = 'msg assistant system';
          n.system.setAttribute('aria-label', '系统状态');
          n.response.append(n.system);
          if (!initial) enterNode(n.system);
        }
        if (n.system.textContent !== system) n.system.textContent = system;
      } else if (n.system) {
        n.system.remove();
        n.system = null;
      }
      if (m.unconfirmed && !busy) {
        if (!n.resend) {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'msg assistant system';
          btn.textContent = '核对并重试此次提交';
          btn.onclick = async () => {
            if (jobBusy || chatRequest || businessBusy) return;
            jobBusy = true;
            syncSend();
            btn.disabled = true;
            try {
              await refreshBusiness();
              const result = await window.weibuChatRespond(
                {
                  text: m.text,
                  requestId: m.requestId,
                  refs: m.refs,
                  context: m.context,
                  expectedRevision: businessSnapshot?.revision,
                },
                { signal: new AbortController().signal, onStatus: () => {}, onDelta: () => {} },
              );
              m.reply = result.text;
              m.jobId = result.jobId;
              m.persisted = result.persisted === true;
              m.unconfirmed = false;
              delete m.statusText;
              await refreshBusiness();
              await refreshApprovals();
              await refreshChatJobs();
            } catch (e) {
              m.statusText = '仍未能确认提交状态，可再次核对。';
            } finally {
              jobBusy = false;
              refreshChat?.(true);
              syncSend();
              btn.disabled = false;
            }
          };
          n.response.append(btn);
          n.resend = btn;
        }
      } else if (n.resend) {
        n.resend.remove();
        n.resend = null;
      }
    });
    if (force || near) {
      el.scrollTo({
        top: el.scrollHeight,
        behavior: !force && appended && !reducedMotion() ? 'smooth' : 'instant',
      });
    }
  }

  function stopWaiting() {
    let req = chatRequest;
    chatRequest = null;
    req.controller.abort();
    if (req.partial) req.message.reply = req.partial;
    req.message.statusText = '已停止等待回复；服务端可能仍在处理。';
    req.message.unconfirmed = true;
    refreshChat?.();
    refreshChatJobs();
    refreshApprovals();
  }

  async function sendDirect(m) {
    m.persisted = false;
    state.messages.push(m);
    const req = {
      message: m,
      controller: new AbortController(),
      partial: '',
      status: '正在等待 AI 回复',
    };
    chatRequest = req;
    refreshChat?.(true);
    try {
      let result = await window.weibuChatRespond(
        {
          text: m.text,
          requestId: m.requestId,
          refs: m.refs,
          context: m.context,
          expectedRevision: businessSnapshot?.revision,
          history: state.messages
            .slice(0, -1)
            .map(({ text, refs, reply, context }) => ({ text, refs, reply, context })),
        },
        {
          signal: req.controller.signal,
          onStatus(text) {
            if (chatRequest !== req || typeof text !== 'string' || !text.trim()) return;
            req.status = text.trim().slice(0, 160);
            refreshChat?.();
          },
          onDelta(chunk) {
            if (chatRequest !== req || typeof chunk !== 'string') return;
            req.partial += chunk;
            refreshChat?.();
          },
        },
      );
      if (chatRequest !== req) return;
      let reply = typeof result === 'string' ? result : (result?.text ?? req.partial);
      if (typeof reply !== 'string' || !reply.trim()) throw Error('Empty reply');
      m.reply = reply.trim();
      if (result?.jobId) m.jobId = result.jobId;
      if (result?.persisted === true) m.persisted = true;
      delete m.statusText;
      await refreshBusiness();
      await refreshApprovals();
      await refreshChatJobs();
    } catch (e) {
      if (chatRequest !== req) return;
      if (req.partial) m.reply = req.partial;
      m.unconfirmed = true;
      m.statusText = '暂时未能收到完整回复，请先查看待处理消息。';
      await refreshBusiness();
      await refreshChatJobs();
      await refreshApprovals();
    } finally {
      if (chatRequest === req) {
        chatRequest = null;
        refreshChat?.();
      }
    }
  }

  return {
    renderMessages, refreshChatJobs, refreshApprovals, stopWaiting, sendDirect,
    isJobBusy: () => jobBusy,
  };
}
