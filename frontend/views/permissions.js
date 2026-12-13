async function permissionSettings() {
  const groups = [
    ['intake', '任务录入与拆解', '新建事项、拆解行动'],
    ['planning', '计划安排与调整', '安排、移动、取消安排及调整顺序'],
    ['actions', '修改与暂缓事项', '修改已有行动、挂起或恢复事项。结束与重启始终需确认'],
    ['calendar', '现实日程', '新增、修改或取消日程，不能免确认'],
    ['knowledge', '长期个人认知', '新增、修订或停用个人知识，不能免确认'],
  ];
  const defaults = {
    intake: 'auto',
    planning: 'auto',
    actions: 'auto',
    calendar: 'confirm',
    knowledge: 'confirm',
  };
  openSheet(
    'AI 权限',
    `<div class="panelbody"><p>仅控制 AI 写入，不限制你的手动操作。禁止任何一项时，包含该操作的整批提案不会执行。</p><div id="permissionFields"></div><p id="permissionStatus" role="status" aria-live="polite">正在读取权限…</p><button id="resetPermissions" class="text-button" disabled>恢复默认</button><p>勾选完成、撤销完成、修改权限与管理密钥始终由你控制。复盘入口始终只读。</p></div><div class="panel-actions"><button id="back">返回</button><button id="savePermissions" class="primary" disabled>保存</button></div>`,
    'settings',
  );
  const host = $('#permissionFields'),
    status = $('#permissionStatus'),
    saveButton = $('#savePermissions'),
    resetButton = $('#resetPermissions');
  $('#back').onclick = settings;
  let loaded;
  try {
    const r = await fetch('/api/ai-permissions');
    if (!r.ok) throw Error('读取失败');
    loaded = await r.json();
    if (host !== $('#permissionFields')) return;
  } catch (e) {
    status.textContent = '无法读取权限，请返回后重试。';
    return;
  }
  let values = { ...loaded.permissions };
  const labels = { auto: '自主', confirm: '需确认', deny: '禁止' };
  const dirty = () => groups.some(([key]) => values[key] !== loaded.permissions[key]);
  const changed = watchSetting(dirty);
  host.innerHTML = groups.map(([key, label, desc]) => {
    const modes = key === 'calendar' || key === 'knowledge' ? ['confirm', 'deny'] : ['auto', 'confirm', 'deny'];
    return `<div class="edit-field">
      <strong>${label}</strong><p id="mode-${key}">${desc}</p>
      <div class="strength-options" role="group" aria-label="${label}" aria-describedby="mode-${key}">
        ${modes.map(v => `<button data-permission="${key}" data-mode="${v}">${labels[v]}</button>`).join('')}
      </div>
    </div>`;
  }).join('');
  const buttons = host.querySelectorAll('button');
  function sync() {
    buttons.forEach(b => b.setAttribute('aria-pressed', String(values[b.dataset.permission] === b.dataset.mode)));
    saveButton.disabled = !dirty();
    resetButton.disabled = groups.every(([key]) => values[key] === defaults[key]);
    changed();
  }
  buttons.forEach(b => b.onclick = () => {
    values[b.dataset.permission] = b.dataset.mode;
    sync();
    status.textContent = dirty() ? '尚未保存。' : '与已保存的权限一致。';
  });
  sync();
  status.textContent = '权限已读取。';
  resetButton.onclick = () => {
    values = { ...defaults };
    sync();
    status.textContent = dirty() ? '已恢复默认选项，尚未保存。' : '与已保存的权限一致。';
  };
  saveButton.onclick = async () => {
    if (!dirty()) return;
    const unlock = lockSheet(saveButton);
    try {
      const r = await fetch('/api/ai-permissions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ permissions: values, expectedRevision: loaded.revision }),
      });
      const v = await r.json();
      if (!r.ok || !v.ok) throw Error(v.error || '保存失败');
      if (host !== $('#permissionFields')) return;
      loaded = v;
      values = { ...v.permissions };
      await refreshBusiness();
      if (host !== $('#permissionFields')) return;
      status.textContent = '已保存。旧提案如已过期，请重新发起。';
      notify('AI 权限已保存');
    } catch (e) {
      status.textContent = e.message + '（如数据已变化，请返回后重新打开。）';
      status.scrollIntoView({block: 'nearest'});
    } finally {
      unlock();
      sync();
    }
  };
}
