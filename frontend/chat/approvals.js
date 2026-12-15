// History and pending decisions have independent request lifetimes. A
// proposal already on screen supersedes the waiting control for that
// exact job, even when the next chat-history read has not arrived yet.
function reconcileDelivery(messages) {
  const ids = new Set([...messages.querySelectorAll('[data-proposal-job]')].map(n => n.dataset.proposalJob));
  if (!ids.size) return;
  messages.querySelectorAll('[data-waiting-job]').forEach(n => {
    if (ids.has(n.dataset.waitingJob)) n.remove();
  });
}

// Only a recorded server proposal can produce an approval. Keep the original
// revision with the card, including when the business snapshot changes.
function createApprovalPanel(isBusy) {
  const scopes = new Map([['planning','规划'],['plan','规划'],['intake','记录事项'],
    ['communicate','交流'],['review','复盘'],['decompose','行动拆解']]);
  let approvalEpoch = 0;
  let approvalSignature = null;
  let submitting = false;
  const panel = $('#approvalList');
  const approvalTypes = {
    createCalendar: '新增日程',
    editCalendar: '修改日程',
    cancelCalendar: '取消日程',
    setMethod: '更新个人方法',
    setKnowledge: '更新个人知识',
    retireKnowledge: '停用个人知识',
    createItem: '新增事项',
    createSingleAction: '新增独立行动',
    deleteAction: '删除行动',
    replaceActions: '替换行动',
    deleteItem: '删除事项',
    decompose: '拆解行动',
    schedule: '安排行动',
    unschedule: '取消安排',
    moveUnit: '移动安排',
    reorderPlan: '调整当日安排',
    suspend: '挂起事项',
    resume: '恢复事项',
    editAction: '修改行动',
    editItem: '修改事项',
    setItemScope: '调整方法范围',
    setDirection: '设置推进方向',
    finishItem: '结束已达成事项',
    reopenItem: '重新开启事项',
    waitForFeedback: '等待必要反馈',
  };
  const approvalFields = {
    title: '标题',
    startsAt: '开始',
    endsAt: '结束',
    starts_at: '开始',
    ends_at: '结束',
    timezone: '时区',
    content: '内容',
    scope: '适用范围',
    key: '方法',
    method_key: '方法',
    certainty: '原确定性',
    kind: '类别',
    status: '状态',
    minutes: '预计分钟',
    note: '备注',
    completionCriterion: '完成标准',
    completion_criterion: '完成标准',
    estimated_minutes: '预计分钟',
    method_scope: '方法范围',
    hold_reason: '挂起原因',
    is_baseline: '基本目标',
    baselineCount: '基本目标单元数',
    position: '位置',
    units: '计划单元',
    day: '日期',
    actions: '行动',
    memberTitles: '单元内的行动',
    actionIds: '行动编号',
    itemId: '事项编号',
    knowledgeId: '知识编号',
    calendarId: '日程编号',
    unitId: '单元编号',
    unitIds: '单元编号',
    dueAt: '截止',
    due_at: '原截止',
    userFloor: '用户设定的基本目标',
    actionId: '操作对象',
    affectedUnits: '受影响的安排',
    methodRefs: '采用的方法',
    item: '事项',
    progress: '最近进展',
    location: '地点',
    outcome: '完成目标',
    validUntil: '有效至',
    valid_until: '有效至',
    baseline: '基本目标',
    protection: '保护',
    holdReason: '挂起原因',
    holdKind: '挂起类型',
    text: '内容',
  };
  function approvalDetails(v) {
    if (v === null) return '未设置';
    if (Array.isArray(v)) return v.map(approvalDetails).join('；');
    if (typeof v === 'object')
      return Object.entries(v)
        .filter(([k]) => k !== 'source')
        .map(([k, x]) => (approvalFields[k] || k) + '：' + approvalDetails(x))
        .join('；');
    return String(v);
  }
  async function refreshApprovals() {
    const host = panel;
    if (!host.isConnected || activeDialog !== 'chat') return;
    const epoch = ++approvalEpoch;
    try {
      const headers = window.WeibuQueueUI ?
        {'X-Weibu-Conversation':encodeURIComponent(state.conversationId)} : {};
      const res = await fetch('/api/approvals',{headers});
      if (!res.ok) throw Error('读取失败');
      const data = await res.json();
      if (epoch !== approvalEpoch || host !== $('#approvalList')) return;
      data.approvals = data.approvals.filter(sameConversation);
      const signature = JSON.stringify(data.approvals);
      if (signature === approvalSignature) return;
      approvalSignature = signature;
      const messages = $('#messages'),
        stick =
          messages && messages.scrollHeight - messages.scrollTop - messages.clientHeight < 100;
      host.textContent = '';
      host.hidden = !data.approvals.length;
      if (data.approvals.length) dismissNotice('approval');
      for (const a of data.approvals) {
        const card = document.createElement('section');
        card.className = 'approval-card';
        card.dataset.proposalJob = a.id;
        card.classList.toggle('stale', a.stale);
        const title = document.createElement('strong');
        title.textContent = a.stale ? '提案已过期 · 未执行' : '待你确认 · 尚未写入';
        card.append(title);
        const raw = document.createElement('details');
        raw.className = 'approval-detail';
        const rawSummary = document.createElement('summary');
        rawSummary.textContent = '查看原话';
        const rawText = document.createElement('div');
        rawText.textContent = a.input;
        raw.append(rawSummary, rawText);
        const sources = document.createElement('div');
        sources.className = 'approval-sources';
        const members = proposalMembers();
        for (const c of a.changes) {
          const row = document.createElement('div');
          row.className = 'approval-row';
          const kind = document.createElement('div');
          kind.className = 'approval-kind';
          kind.textContent = approvalTypes[c.type] || c.type;
          row.append(kind);
          const p = c.payload || {},
            before = c.before || {},
            names = members(c),
            facts = [];
          const headline = document.createElement('div');
          headline.className = 'approval-title';
          const memory = c.type === 'setMethod' || c.type === 'setKnowledge';
          const scope = p.scope || before.scope;
          const topic = memory ? [
            scope && scope !== 'all' ? scopes.get(scope) || scope : '',
            p.key || before.method_key,
          ].filter(Boolean).join(' · ') : '';
          const fullHeadline = String(
            p.title ||
              (['moveUnit','unschedule'].includes(c.type) && recordedUnitTitle(before)) ||
              before.title ||
              (names.length
                ? names.map((x) => x.title).join('、')
                : p.content || c.alias || '查看具体修改'),
          );
          headline.textContent = taskShort(fullHeadline, 32);
          if (c.type === 'schedule' && names.length) {
            for (const item of names) {
              const action = document.createElement('div');
              action.className = 'approval-action';
              action.innerHTML = taskInfo(
                {
                  title: item.title,
                  criterion: item.completion_criterion,
                  min: item.estimated_minutes,
                  note: item.note,
                  ...actionContext(
                    (businessSnapshot?.raw?.actions || []).find(
                      (x) => String(x.id) === String(item.id),
                    ) || item,
                    businessSnapshot?.raw?.tasks ?? businessSnapshot?.raw?.items ?? [],
                    businessSnapshot?.raw?.stages ?? [],
                  ),
                },
                { showDetails: true },
              );
              row.append(action);
            }
          } else if (!memory) {
            if (c.type === 'reorderPlan' && p.day) headline.textContent = p.day;
            row.append(headline);
          }
          else {
            if (topic) {
              headline.textContent = topic;
              row.append(headline);
            }
            const wording = document.createElement('dl');
            wording.className = 'approval-wording';
            const add = (name, value) => {
              const label = document.createElement('dt'), copy = document.createElement('dd');
              label.textContent = name;
              copy.textContent = value;
              wording.append(label,copy);
            };
            if (before.content) add('原来',before.content);
            if (p.content) add(before.content ? '改为' : '拟记下',p.content);
            if (wording.childElementCount) row.append(wording);
          }
          const changes = compareProposal(c);
          if (changes) row.append(changes.box);
          const shown = key => changes?.passed.has(key);
          if (p.dueAt !== undefined && !shown('dueAt'))
            facts.push(p.dueAt ? '截止 ' + p.dueAt : '移除截止日期');
          if (['unschedule','moveUnit'].includes(c.type) && before.day) {
            if (!shown('day')) facts.push('从 '+before.day+' 移出整组，保留行动');
            if (before.is_baseline && before.userFloor)
              facts.push('少一组基本行动，原目标仍为 '+before.userFloor+' 组');
          }
          if (before.affectedUnits?.length)
            facts.push('会退回 ' + [...new Set(before.affectedUnits.map(u=>u.day))].join('、') + ' 的相关安排');
          if (c.type==='setKnowledge') {
            facts.push('范围 '+preferenceScope(p.scope || before.scope || 'all'));
            const end = p.validUntil===undefined ? before.valid_until : p.validUntil;
            facts.push(end ? preferenceEnd(end) : before.valid_until ? '取消原有效期，长期保留' : '长期保留');
          }
          if (p.location !== undefined && !shown('location')) facts.push(p.location ? '地点 ' + p.location : '移除地点');
          if (p.note && c.type.endsWith('Calendar') && !shown('note')) facts.push('备注 ' + p.note);
          if (p.day && c.type !== 'reorderPlan' && !shown('day')) facts.push('日期 ' + p.day);
          if (!shown('baseline') && (typeof p.baseline === 'boolean' ||
              (['schedule','moveUnit'].includes(c.type) && !('baseline' in p))))
            facts.push(p.baseline ? '列入基本目标' : '可选行动');
          if (Number.isInteger(p.baselineCount) && !shown('baselineCount'))
            facts.push('基本目标共 ' + p.baselineCount + ' 个行动单元');
          const start = !shown('startsAt') && (p.startsAt || p.starts_at);
          const end = !shown('endsAt') && (p.endsAt || p.ends_at);
          const interval = start && end && proposalInterval(start,end);
          if (interval) facts.unshift(interval);
          else {
            if (start) facts.push('开始 ' + start);
            if (end) facts.push('结束 ' + end);
          }
          const minutes = p.minutes ?? p.estimated_minutes ?? before.estimated_minutes;
          if (Number.isFinite(minutes) && !shown('minutes')) facts.push('预计 ' + minutes + ' 分钟');
          if (names.length) {
            const ms = names.map((x) => x.estimated_minutes);
            if (ms.length > 1 && ms.every((v) => Number.isFinite(v) && v > 0))
              facts.push(ms.length + ' 项 · 共 ' + ms.reduce((a, b) => a + b, 0) + ' 分钟');
          }
          if (Array.isArray(p.actionIds) && p.actionIds.length > names.length)
            facts.push('含 ' + (p.actionIds.length - names.length) + ' 项待解析引用');
          if (p.completionCriterion && !shown('completionCriterion')) {
            const criterion = String(p.completionCriterion);
            facts.push(taskShort(criterion, 35));
          }
          const fact = document.createElement('div');
          fact.className = 'approval-facts';
          fact.textContent = facts.join(' · ');
          if (facts.length) {
            if (c.type === 'schedule' && names.length)
              row.insertBefore(fact, row.querySelector('.approval-action'));
            else row.append(fact);
          }
          const details = document.createElement('details');
          details.className = 'approval-detail';
          const ds = document.createElement('summary');
          ds.textContent = '完整修改内容';
          if (!changes && (
            ![
              'schedule',
              'createItem',
              'createSingleAction',
              'decompose',
              'createCalendar',
              'setMethod',
              'setKnowledge',
            ].includes(c.type) ||
            c.type === 'decompose'
          ))
            details.open = true;
          const body = document.createElement('div');
          body.textContent =
            (!memory && fullHeadline !== taskShort(fullHeadline, 32)
              ? '完整标题：' + fullHeadline + '\n'
              : '') +
            (c.alias ? '关联名称：' + c.alias + '\n' : '') +
            (c.before ? '原内容：' + approvalDetails(c.before) + '\n' : '') +
            '拟执行：' +
            approvalDetails(c.payload);
          details.append(ds, body);
          // Keep the audit trail attached to its own change for a batch.
          (a.changes.length === 1 ? sources : row).append(details);
          card.append(row);
        }
        sources.append(raw);
        card.append(sources);
        const status = document.createElement('p');
        status.setAttribute('role', 'status');
        status.textContent = a.stale
          ? '数据已更新，请拒绝此提案后重新发起。'
          : '确认会提交以上全部修改。';
        card.append(status);
        const controls = document.createElement('div');
        controls.className = 'quick-actions';
        for (const accept of [false, true]) {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.append(inkRun(accept ? '确认全部' : '不修改'));
          btn.disabled = accept && a.stale;
          btn.onclick = async () => {
            if (isBusy() || chatRequest || businessBusy || submitting) return;
            submitting = true;
            const buttons = [...controls.querySelectorAll('button')];
            buttons.forEach((b) => (b.disabled = true));
            card.setAttribute('aria-busy','true');
            status.classList.remove('failed');
            status.textContent = accept ? '已收到确认，正在提交修改…' : '正在提交拒绝决定…';
            try {
              const res = await fetch('/api/approvals', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id: a.id, accept, expectedRevision: a.baseRevision }),
              });
              const out = await res.json();
              if (!res.ok) throw Error(out.error || '操作失败');
              if (!window.WeibuQueueUI) {
                let m = state.messages.find((m) => m.jobId === a.id);
                if (!m) {
                  m = { text: a.input, refs: [], persisted: true, jobId: a.id };
                  state.messages.push(m);
                }
                m.reply = accept ? '已确认并保存。' : '已拒绝，未修改业务数据。';
                m.unconfirmed = false;
                delete m.statusText;
                refreshChat?.(true);
              } else if (panel.isConnected) await window.WeibuQueueUI.poll(true);
              await refreshBusiness();
              await refreshApprovals();
              if (host.hidden) notify(accept ? '已确认并保存' : '已拒绝，未修改数据', 'approval');
            } catch (e) {
              status.classList.add('failed');
              status.textContent = '操作结果尚未确认。' + e.message;
              buttons.forEach((b) => (b.disabled = false));
              if (a.stale) buttons[1].disabled = true;
            } finally {
              card.removeAttribute('aria-busy');
              submitting = false;
            }
          };
          controls.append(btn);
        }
        card.append(controls);
        host.append(card);
      }
      if (messages) reconcileDelivery(messages);
      if (stick)
        requestAnimationFrame(() => {
          if (messages.isConnected) showChatEnd(messages);
        });
    } catch (e) {
      if (epoch === approvalEpoch && host === $('#approvalList')) {
        approvalSignature = null;
        host.hidden = false;
        host.textContent = '未能读取待确认提案，请关闭对话后重试。';
      }
    }
  }


  return refreshApprovals;
}
