// Only a recorded server proposal can produce an approval. Keep the original
// revision with the card, including when the business snapshot changes.
function createApprovalPanel(isBusy) {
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
    decompose: '拆解行动',
    schedule: '安排行动',
    unschedule: '取消安排',
    moveUnit: '移动安排',
    reorderPlan: '调整顺序',
    suspend: '挂起事项',
    resume: '恢复事项',
    editAction: '修改行动',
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
    is_baseline: '保底',
    position: '位置',
    units: '计划单元',
    day: '日期',
    actions: '行动',
    actionIds: '行动编号',
    itemId: '事项编号',
    knowledgeId: '知识编号',
    calendarId: '日程编号',
    unitId: '单元编号',
    unitIds: '单元编号',
    dueAt: '截止',
    outcome: '完成目标',
    validUntil: '有效至',
    valid_until: '有效至',
    baseline: '保底',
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
      const res = await fetch('/api/approvals');
      if (!res.ok) throw Error('读取失败');
      const data = await res.json();
      if (epoch !== approvalEpoch || host !== $('#approvalList')) return;
      const signature = JSON.stringify(data.approvals);
      if (signature === approvalSignature) return;
      approvalSignature = signature;
      const messages = $('#messages'),
        stick =
          messages && messages.scrollHeight - messages.scrollTop - messages.clientHeight < 100;
      host.textContent = '';
      host.hidden = !data.approvals.length;
      for (const a of data.approvals) {
        const card = document.createElement('section');
        card.className = 'approval-card';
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
        for (const c of a.changes) {
          const row = document.createElement('div');
          row.className = 'approval-row';
          const kind = document.createElement('div');
          kind.className = 'approval-kind';
          kind.textContent = approvalTypes[c.type] || c.type;
          row.append(kind);
          const p = c.payload || {},
            before = c.before || {},
            names = Array.isArray(before.actions) ? before.actions : [],
            facts = [];
          const headline = document.createElement('div');
          headline.className = 'approval-title';
          const fullHeadline = String(
            p.title ||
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
          } else row.append(headline);
          if (p.day) facts.push('日期 ' + p.day);
          if (p.startsAt || p.starts_at) facts.push('开始 ' + (p.startsAt || p.starts_at));
          if (p.endsAt || p.ends_at) facts.push('结束 ' + (p.endsAt || p.ends_at));
          const minutes = p.minutes ?? p.estimated_minutes ?? before.estimated_minutes;
          if (Number.isFinite(minutes)) facts.push('预计 ' + minutes + ' 分钟');
          if (c.type === 'setMethod' || c.type === 'setKnowledge') {
            if (before.content) facts.push('原：' + before.content);
            if (p.content) facts.push('改为：' + p.content);
          }
          if (names.length) {
            const ms = names.map((x) => x.estimated_minutes);
            if (ms.length > 1 && ms.every((v) => Number.isFinite(v) && v > 0))
              facts.push(ms.length + ' 项 · 共 ' + ms.reduce((a, b) => a + b, 0) + ' 分钟');
            if (Array.isArray(p.actionIds) && p.actionIds.length > names.length)
              facts.push('含 ' + (p.actionIds.length - names.length) + ' 项待解析引用');
          }
          if (p.completionCriterion) {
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
          if (
            ![
              'schedule',
              'createItem',
              'decompose',
              'createCalendar',
              'setMethod',
              'setKnowledge',
            ].includes(c.type) ||
            c.type === 'decompose'
          )
            details.open = true;
          const body = document.createElement('div');
          body.textContent =
            (fullHeadline !== taskShort(fullHeadline, 32)
              ? '完整标题：' + fullHeadline + '\n'
              : '') +
            (c.alias ? '关联名称：' + c.alias + '\n' : '') +
            (c.before ? '原内容：' + approvalDetails(c.before) + '\n' : '') +
            '拟执行：' +
            approvalDetails(c.payload);
          details.append(ds, body);
          row.append(details);
          card.append(row);
        }
        card.append(raw);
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
          btn.textContent = accept ? '确认全部' : '不修改';
          btn.disabled = accept && a.stale;
          btn.onclick = async () => {
            if (isBusy() || chatRequest || businessBusy || submitting) return;
            submitting = true;
            const buttons = [...controls.querySelectorAll('button')];
            buttons.forEach((b) => (b.disabled = true));
            try {
              const res = await fetch('/api/approvals', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id: a.id, accept, expectedRevision: a.baseRevision }),
              });
              const out = await res.json();
              if (!res.ok) throw Error(out.error || '操作失败');
              let m = state.messages.find((m) => m.jobId === a.id);
              if (!m) {
                m = { text: a.input, refs: [], persisted: true, jobId: a.id };
                state.messages.push(m);
              }
              m.reply = accept ? '已确认并保存。' : '已拒绝，未修改业务数据。';
              m.unconfirmed = false;
              delete m.statusText;
              refreshChat?.(true);
              await refreshBusiness();
              await refreshApprovals();
              notify(accept ? '已确认并保存' : '已拒绝，未修改数据');
            } catch (e) {
              status.textContent = e.message;
              buttons.forEach((b) => (b.disabled = false));
              if (a.stale) buttons[1].disabled = true;
            } finally {
              submitting = false;
            }
          };
          controls.append(btn);
        }
        card.append(controls);
        host.append(card);
      }
      if (stick)
        requestAnimationFrame(() => {
          if (messages.isConnected) messages.scrollTop = messages.scrollHeight;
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
