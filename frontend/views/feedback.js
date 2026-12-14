let feedbackDraft = '',
  feedbackId = null;
// The Android document picker returns after the HTTP export has completed.
// Keep the receipt tied to the sheet that requested it, even if the user leaves.
let pendingFeedbackExport = null;
window.weibuFeedbackExportResult = message => {
  const target = pendingFeedbackExport;
  pendingFeedbackExport = null;
  if (!target?.status.isConnected) return false;
  target.status.textContent = message + '。';
  target.button.disabled = false;
  return true;
};

function feedbackTime(value) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return value;
  return date.toLocaleString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false,
  });
}

function productFeedback(returnTo = settings) {
  openSheet(
    '微步使用建议',
    `<div class="panelbody"><p>这里的建议用于改进微步，不会交给模型，也不会改变你的任务或计划。</p><div class="edit-field"><label for="feedbackText">你的建议或遇到的问题</label><textarea id="feedbackText" rows="5" aria-describedby="feedbackLimit"></textarea><small id="feedbackLimit" role="alert" hidden></small></div><p id="feedbackStatus" role="status" aria-live="polite">正在读取已保存建议…</p><div class="panel-actions"><button id="saveFeedback" class="primary">保存建议</button><button id="exportFeedback" disabled>导出建议</button></div><div id="feedbackRecords"></div></div><div class="panel-actions"><button id="back">返回</button></div>`,
    'settings',
  );
  const area = $('#feedbackText'),
    status = $('#feedbackStatus'),
    saveBtn = $('#saveFeedback'),
    exportBtn = $('#exportFeedback'),
    list = $('#feedbackRecords');
  let loadEpoch = 0;
  const warning = $('#feedbackLimit');
  area.value = feedbackDraft;
  const validate = () => {
    const length = Array.from(area.value).length;
    const tooLong = length > 16000;
    warning.hidden = !tooLong;
    warning.textContent = tooLong ? `共 ${length} 个字符，最多可保存 16000 个。` : '';
    area.setAttribute('aria-invalid', String(tooLong));
    saveBtn.disabled = !area.value.trim() || tooLong;
  };
  validate();
  $('#back').onclick = returnTo;
  area.oninput = () => {
    if (feedbackDraft !== area.value) {
      feedbackDraft = area.value;
      feedbackId = null;
    }
    validate();
  };
  async function loadFeedback() {
    const epoch = ++loadEpoch;
    try {
      const r = await fetch('/api/product-feedback');
      if (!r.ok) throw Error();
      const data = await r.json();
      if (epoch !== loadEpoch || !list.isConnected) return;
      list.textContent = '';
      for (const record of [...data.records].reverse()) {
        const section = document.createElement('div');
        section.className = 'edit-field';
        const meta = document.createElement('small');
        meta.textContent = feedbackTime(record.created_at) + ' · ' + record.version_name;
        const text = document.createElement('p');
        text.textContent = record.text;
        section.append(meta, text);
        list.append(section);
      }
      exportBtn.disabled = !data.records.length;
      status.textContent = `已保存 ${data.records.length} 条建议。`;
    } catch (e) {
      if (epoch !== loadEpoch || !list.isConnected) return;
      status.textContent = '无法读取建议，请重试。';
      exportBtn.disabled = true;
    }
  }
  saveBtn.onclick = async () => {
    if (saveBtn.disabled) return;
    ++loadEpoch;
    const unlock = lockSheet(saveBtn);
    let saved = false;
    feedbackDraft = area.value;
    feedbackId =
      feedbackId ||
      globalThis.crypto?.randomUUID?.() ||
      'feedback-' + Date.now() + '-' + Math.random().toString(36).slice(2);
    try {
      const r = await fetch('/api/product-feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: feedbackId, text: feedbackDraft }),
      });
      const v = await r.json();
      if (!r.ok || !v.ok) throw Error();
      feedbackDraft = '';
      feedbackId = null;
      area.value = '';
      saved = true;
      notify('建议已保存');
    } catch (e) {
      status.textContent = '未确认保存结果，原文仍保留，请重试同一次提交。';
    } finally {
      unlock();
      validate();
    }
    if (saved) await loadFeedback();
  };
  exportBtn.onclick = async () => {
    if (pendingFeedbackExport) return notify('已有导出正在处理');
    const unlock = lockSheet(exportBtn, '正在导出…');
    try {
      const r = await fetch('/api/product-feedback-export');
      if (!r.ok) throw Error();
      const out = await r.json();
      if (!out.count) {
        status.textContent = '暂无可导出的建议。';
        return;
      }
      if (window.WeibuFiles?.saveFeedback) {
        pendingFeedbackExport = {status, button: exportBtn};
        status.textContent = '请选择文件保存位置。';
        window.WeibuFiles.saveFeedback(out.filename, out.text);
      } else {
        const url = URL.createObjectURL(
          new Blob([out.text], { type: 'text/markdown;charset=utf-8' }),
        );
        const a = document.createElement('a');
        a.href = url;
        a.download = out.filename;
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
        status.textContent = '已发起文件下载。';
      }
    } catch (e) {
      pendingFeedbackExport = null;
      status.textContent = '导出未完成，请重试。';
    } finally {
      unlock();
      if (pendingFeedbackExport) exportBtn.disabled = true;
    }
  };
  loadFeedback();
}
function versionSettings() {
  if (window.WeibuUpdates) return updateSettings();
  openSheet(
    '版本检查与更新',
    `<div class="panelbody"><p id="currentVersion">正在读取安装版本…</p><p id="updateStatus" role="status" aria-live="polite"></p><button id="checkUpdate" class="primary" disabled>检查更新</button><div id="updateResult"></div><p>更新需使用原发布者提供的 APK。保持相同应用 ID、签名及递增版本号，才能保留现有安装数据。请勿为了更新卸载旧版。</p></div><div class="panel-actions"><button id="back">返回</button></div>`,
    'settings',
  );
  const current = $('#currentVersion'),
    status = $('#updateStatus'),
    btn = $('#checkUpdate'),
    result = $('#updateResult');
  $('#back').onclick = settings;
  fetch('/api/version')
    .then(async (r) => {
      if (!r.ok) throw Error();
      const v = await r.json();
      current.textContent = '当前版本 ' + v.versionName + '（' + v.versionCode + '）';
      status.textContent = v.channelConfigured
        ? '点击检查更新。'
        : '尚未配置发布渠道，可从原发布者获取新版 APK。';
      btn.disabled = !v.channelConfigured;
    })
    .catch(() => {
      status.textContent = '无法读取安装版本。';
    });
  btn.onclick = async () => {
    btn.disabled = true;
    result.textContent = '';
    status.textContent = '正在检查发布渠道…';
    try {
      const r = await fetch('/api/version-check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: '{}',
      });
      if (!r.ok) throw Error();
      const v = await r.json();
      status.textContent = v.message;
      if (v.status === 'available') {
        const title = document.createElement('strong');
        title.textContent = '新版本 ' + v.versionName;
        const notes = document.createElement('p');
        notes.style.whiteSpace = 'pre-wrap';
        notes.textContent = v.notes;
        const link = document.createElement('a');
        link.textContent = '前往发布渠道下载';
        const u = new URL(v.downloadUrl);
        if (u.protocol !== 'https:') throw Error();
        link.href = u.href;
        link.rel = 'noreferrer';
        result.append(title, notes, link);
      }
    } catch (e) {
      status.textContent = '检查未完成，请稍后重试。';
    } finally {
      btn.disabled = false;
    }
  };
}
