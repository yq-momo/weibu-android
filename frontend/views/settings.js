function settings() {
  const rows = [
    ['strength', 'intensity', '今日目标强度', currentStrength(), strengthSettings],
    ...mindSettingsRows(),
    ['connection', 'link', 'AI 连接', '读取中…', modelSettings],
    ['permissions', 'shield', 'AI 权限', '自主与确认', permissionSettings],
    ['feedback', 'feedback', '微步使用建议', '查看与导出', () => productFeedback()],
    ['version', 'update', '版本检查与更新', updateDetail(), versionSettings],
    ['data', 'database', '数据管理', '本机数据', dataSettings],
  ];
  openSheet('设置', `<div class="panelbody settings-list">
    ${rows.map(([key, glyph, label, detail]) => `
      <button class="settings-row" data-set="${key}">
        ${icon(glyph, 21)}<span>${label}</span><small>${esc(detail)}</small>${icon('right', 16)}
      </button>`).join('')}
  </div>`, 'settings');
  for (const [key, , , , show] of rows) $(`[data-set="${key}"]`).onclick = show;
  const connection = $('[data-set="connection"]');
  function showStatus(value) {
    if (!connection.isConnected) return;
    connection.querySelector('small').textContent = value;
    // Older Android accessibility trees cache a button's initial child text.
    connection.setAttribute('aria-label', 'AI 连接 ' + value);
  }
  readModelConfig().then(config => {
    showStatus(config.readOnly ? '离线体验' : config.configError ? '需检查'
      : config.configured ? '已配置' : '未配置');
  }).catch(() => showStatus('读取失败'));
}

function settingsPanel(title, body, save = true) {
  openSheet(title, `<div class="panelbody">${body}</div>
    <div class="panel-actions"><button id="back">返回</button>
    ${save ? '<button class="primary" id="saveSetting">保存</button>' : ''}</div>`, 'settings');
  $('#back').onclick = settings;
}

// Subpanels use explicit Cancel to discard. Escape, Android Back and the
// transparent backdrop must not silently discard an unfinished change.
function watchSetting(dirty) {
  const back = $('#back');
  const close = $('#close');
  const update = () => {
    back.textContent = dirty() ? '取消' : '返回';
    close.hidden = dirty();
  };
  confirmClose = () => {
    if (!dirty()) return true;
    notify('还有未保存的修改，请点保存或取消');
    return false;
  };
  update();
  return update;
}

function strengthSettings() {
  const initial = currentStrength();
  let choice = initial;
  settingsPanel('今日目标强度', `<div class="edit-field">
    <label id="strengthLabel">规划倾向</label>
    <div class="strength-options" role="group" aria-labelledby="strengthLabel">
      ${Object.keys(intensityValues).map(label => `
        <button data-strength="${label}" aria-pressed="${initial === label}">${label}</button>`).join('')}
    </div>
    <p>微步安排计划时会参考这个偏好。不会固定每天的时长或叶片数，也不会自动重排已有计划。</p>
    <p role="alert" id="strengthError" hidden></p>
  </div>`);
  const save = $('#saveSetting');
  const changed = watchSetting(() => choice !== initial);
  const options = document.querySelectorAll('[data-strength]');
  save.disabled = true;
  options.forEach(button => button.onclick = () => {
    choice = button.dataset.strength;
    options.forEach(b => b.setAttribute('aria-pressed', String(b === button)));
    save.disabled = choice === initial;
    changed();
  });
  save.onclick = async () => {
    if (businessBusy || !Object.keys(intensityValues).includes(choice)) return;
    const unlock = lockSheet(save);
    try {
      if (currentStrength() !== initial) throw Error('强度已在别处更新，请返回后重新打开。');
      await commandBusiness('setPlanningIntensity', { intensity: intensityValues[choice] });
      if (currentStrength() !== choice) throw Error('未能确认强度是否已保存，请返回后重新查看。');
      closeSheet(true);
      render();
      notify('已保存规划倾向');
    } catch (error) {
      unlock();
      const message = $('#strengthError');
      message.hidden = false;
      message.textContent = error.message;
    }
  };
}

function dataSettings() {
  const { raw } = businessSnapshot;
  settingsPanel('数据管理', `<div class="data-panel">
    <h3>本机记录</h3>
    <dl>
      <div><dt>事项</dt><dd>${(raw.tasks ?? raw.items).length} 条</dd></div>
      <div><dt>行动</dt><dd>${raw.actions.length} 条</dd></div>
    </dl>
    <p>统计包含已完成的记录。</p>
    <p>${window.WeibuFiles
      ? '微步将记录保存在本机。卸载应用或清除应用数据会丢失本地记录。'
      : '网页里的记录保存在运行微步的服务中。临时预览结束后，记录可能被清除。'}${window.WeibuUpdates
      ? '升级时只在本机保留最近一次更新前的数据库副本。该副本不能用于换机，卸载也会删除副本。'
      : '当前版本尚未开放完整备份与导入。'}</p>
    <p>「微步使用建议」可以单独导出，不包含任务、聊天或模型配置。</p>
    <button id="viewSuggestions" class="text-button">查看与导出使用建议 ${icon('right', 16)}</button>
  </div>`, false);
  $('#viewSuggestions').onclick = () => productFeedback(dataSettings);
}
