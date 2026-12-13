function modelField(id, label, type, placeholder, hint) {
  return `<div class="model-field">
    <div class="model-label">
      <label for="${id}">${label}</label>
      <button type="button" class="model-help" aria-label="${label}填写说明"
        aria-expanded="false" aria-controls="${id}Help">${chatGlyph('help')}</button>
    </div>
    <input id="${id}" type="${type}" autocomplete="off" autocapitalize="none"
      spellcheck="false" placeholder="${placeholder}" aria-describedby="modelStatus">
    <p class="model-hint" id="${id}Help" hidden>${hint}</p>
  </div>`;
}

function modelFields() {
  return `<div class="edit-field model-config">
    ${modelField('modelEndpoint', '接口地址', 'url', 'https://…/chat/completions',
      '填写服务商提供的完整 HTTPS Chat Completions 地址。例如 https://api.example.com/v1/chat/completions。')}
    ${modelField('modelName', '模型 ID', 'text', '服务商提供的模型标识',
      '按服务商文档填写，保留大小写、版本和前缀。所选模型需要支持工具调用。')}
    ${modelField('modelKey', 'API Key', 'password', '首次配置必填',
      '从服务商的密钥管理页复制密钥本身。只有接口地址和模型 ID 都不变时，才可留空沿用原密钥。')}
    <details>
      <summary>填写规则与常见错误</summary>
      <p>如果服务商提供的是以 /v1 结尾的基础地址，请按其文档补齐请求路径。已经是完整地址时无需再拼接。</p>
      <p>微步使用 HTTPS 和 Bearer 认证，不支持重定向。401 或 403 通常需要检查密钥与权限，404 请检查地址和模型 ID，429 请检查额度或限速。</p>
      <p>保存配置不会验证连接。要检查模型是否能执行基本工具调用，请点测试连接。</p>
    </details>
    <p id="modelStatus" role="status" aria-live="polite">正在读取配置…</p>
    <button id="testModel" type="button" disabled>测试连接</button>
    <p class="model-test-note">测试发送一条非个人消息，可能产生少量费用。保存后，排队中的消息将使用这份配置继续处理。</p>
  </div>`;
}

async function modelSettings(fromChat = false) {
  settingsPanel('AI 连接', modelFields());
  if (fromChat === true) $('#back').onclick = () => openChat();
  const endpoint = $('#modelEndpoint'), name = $('#modelName'), key = $('#modelKey'),
    status = $('#modelStatus'), test = $('#testModel'), save = $('#saveSetting');
  const fields = [endpoint, name, key];
  const buttons = document.querySelectorAll('.model-help');
  buttons.forEach(button => button.onclick = () => {
    const open = button.getAttribute('aria-expanded') !== 'true';
    buttons.forEach(b => {
      b.setAttribute('aria-expanded', String(open && b === button));
      document.getElementById(b.getAttribute('aria-controls')).hidden = !open || b !== button;
    });
  });
  const params = () => ({
    endpoint: endpoint.value.trim(), model: name.value.trim(), key: key.value,
  });
  const disableForm = disabled => {
    for (const field of [...fields, test, save]) field.disabled = disabled;
  };
  // A slow read from a previous visit must never populate a later form.
  disableForm(true);
  let config;
  try {
    config = await readModelConfig();
  } catch {
    status.textContent = '未能读取配置，请返回后重试。';
    return;
  }
  if (!status.isConnected) return;
  if (config.readOnly) {
    const form = status.closest('.model-config');
    status.textContent = '离线体验不连接真实模型。这里只能查看填写说明，请勿输入密钥。';
    form.prepend(status);
    form.querySelector('.model-test-note').hidden = true;
    test.hidden = true;
    save.hidden = true;
    return;
  }
  disableForm(false);
  endpoint.value = config.endpoint || '';
  name.value = config.model || '';
  const initial = params();
  const unchanged = () => params().endpoint === initial.endpoint && params().model === initial.model;
  const reuse = () => config.configured && unchanged();
  const savedText = config.configError
    ? '原配置无法读取，请重新配置；本地任务仍可使用。'
    : config.configured ? '已配置（尚未验证远程模型）' : '尚未配置';
  const changed = watchSetting(() => !unchanged() || !!key.value);
  const update = () => {
    key.placeholder = reuse() ? '留空沿用已保存的密钥' : config.configured ? '更改地址或模型时请重填' : '首次配置必填';
    status.textContent = unchanged() && !key.value ? savedText : '配置已修改（尚未测试）';
    status.classList.remove('failed');
    changed();
  };
  fields.forEach(field => field.oninput = update);
  update();

  function showError(message, field) {
    status.classList.add('failed');
    status.textContent = message;
    if (field) field.focus();
    else status.scrollIntoView({ block: 'nearest' });
  }
  async function submit(probe) {
    const values = params();
    try {
      const url = new URL(values.endpoint);
      if (url.protocol !== 'https:' || !url.hostname || url.username || url.password || url.hash) throw Error();
    } catch {
      showError('请填写完整的 HTTPS 接口地址。', endpoint);
      return;
    }
    if (!values.model) return showError('请填写模型 ID。', name);
    if (!values.key.trim() && (!reuse() || values.key)) {
      showError(config.configured ? '接口或模型变更后，需要重新填写 API Key。' : '请填写 API Key。', key);
      return;
    }
    status.classList.remove('failed');
    status.textContent = probe ? '正在测试连接与工具调用…' : '正在保存…';
    // Probes may be dismissed. Only a write holds the sheet until its receipt arrives.
    const unlock = probe ? () => disableForm(false) : lockSheet(save);
    if (probe) disableForm(true);
    try {
      const response = await fetch(probe ? '/api/model-test' : '/api/model-config', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(values),
      });
      const result = await response.json();
      if (!status.isConnected) return;
      if (probe) {
        status.textContent = result.message || '测试未通过，请检查接口地址、模型和密钥。';
        status.classList.toggle('failed', !response.ok || !result.ok);
      } else if (!response.ok || !result.ok) {
        showError(result.error || '配置未保存，请检查后重试。');
      } else {
        closeSheet(true);
        if (fromChat === true) openChat();
        notify('已保存模型配置');
      }
    } catch {
      if (status.isConnected) showError(probe ? '未获得测试结果，请检查本地服务后重试。' : '未能确认配置是否已保存，请重新打开查看。');
    } finally {
      unlock();
    }
  }
  test.onclick = () => submit(true);
  save.onclick = () => submit(false);
}
