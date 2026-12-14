// The direct APK is the only build with this native capability.
let updateState = null;
let updateNoticeCode = 0;
let updateRefresh = null;

function updateDetail() {
  if (!updateState) return '';
  if (updateState.ready) return '待安装';
  if (updateState.busy === 'download') return '正在下载';
  return updateState.status === 'available' ? '有新版' : '';
}

function showUpdateState(next) {
  updateState = next;
  const row = $('[data-set="version"] small');
  if (row) row.textContent = updateDetail();
  const available = Boolean(next.notify && next.status === 'available');
  $('#app').classList.toggle('update-found', available);
  const growth = $('[data-nav="growth"]');
  if (growth) {
    if (available) growth.setAttribute('aria-label', '生长，设置里有新版');
    else growth.removeAttribute('aria-label');
  }
  const prior = $('#updateNotice');
  if (!available || activeDialog || selection || document.hidden || next.busy) {
    prior?.remove();
    return;
  }
  if (updateNoticeCode === next.versionCode) return;
  prior?.remove();
  const notice = document.createElement('aside');
  notice.className = 'update-notice';
  notice.id = 'updateNotice';
  notice.setAttribute('aria-label', '版本提醒');
  notice.innerHTML = `<button id="viewUpdate">${icon('update', 19)}<span role="status"></span>${icon('right', 15)}</button>
    <button id="laterUpdate">稍后</button>`;
  notice.querySelector('span').textContent = next.ready ? '新版已下载，查看安装' : '微步有新版，查看更新';
  notice.querySelector('#viewUpdate').onclick = () => {
    notice.remove();
    if (!activeDialog && !selection) updateSettings();
  };
  notice.querySelector('#laterUpdate').onclick = () => notice.remove();
  $('#nav').before(notice);
  updateNoticeCode = next.versionCode;
  setTimeout(() => notice.remove(), 18000);
}

async function updateRequest(action, options = {}) {
  const response = await fetch('/api/update', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({action, ...options}),
  });
  if (!response.ok) throw Error('更新操作未完成');
  const next = await response.json();
  showUpdateState(next);
  return next;
}

function startUpdateChecks() {
  if (!window.WeibuUpdates) return;
  const resume = async () => {
    if (document.hidden || updateRefresh) return;
    // Foreground events can repeat. The service persists the actual check time and opt-out.
    try {
      updateRefresh = updateRequest('resume');
      await updateRefresh;
    } catch {
      // Failed update discovery must not interrupt local work or edit the current sheet.
    } finally {
      updateRefresh = null;
    }
  };
  document.addEventListener('visibilitychange', resume);
  window.addEventListener('online', resume);
  setInterval(resume, 15 * 60 * 1000);
  setTimeout(resume, 900);
}

function updateSettings() {
  $('#updateNotice')?.remove();
  openSheet('版本检查与更新', `<div class="panelbody update-panel">
    <div class="version-mark"><span>${icon('update', 27)}</span>
      <div><h3>微步 · 轻舟</h3><p id="currentVersion">正在读取安装版本…</p></div></div>
    <p id="updateStatus" role="status" aria-live="polite"></p>
    <section id="updateResult" hidden>
      <strong id="newVersion"></strong><p id="releaseNotes"></p>
      <small id="updateSize"></small>
      <progress id="downloadProgress" aria-label="下载进度" hidden></progress>
      <div class="panel-actions">
        <button id="skipUpdate">跳过本版</button><button id="getUpdate" class="primary">下载新版</button>
      </div>
    </section>
    <button id="checkUpdate" disabled>检查更新</button>
    <label class="automatic" for="automaticUpdates">自动检查更新
      <input type="checkbox" id="automaticUpdates" disabled></label>
    <small>使用微步时，每 6 小时向 GitHub 检查一次。失败后 1 小时再试。不会上传任务、聊天或模型配置。下载和安装都由你确认。</small>
    <p class="safety">同一正式版可直接更新。升级前会在本机留一份数据库副本。请勿卸载或清除数据。</p>
    <small id="snapshotInfo"></small>
    </div><div class="panel-actions"><button id="back">返回</button></div>`, 'settings');
  const current = $('#currentVersion'), status = $('#updateStatus'), card = $('#updateResult'),
    check = $('#checkUpdate'), automatic = $('#automaticUpdates'), primary = $('#getUpdate'),
    skip = $('#skipUpdate'), progress = $('#downloadProgress'), snapshot = $('#snapshotInfo');
  $('#back').onclick = settings;
  let next, poll, revision = 0;

  function paint(value) {
    if (!current.isConnected) return;
    next = value;
    const down = value.busy === 'download';
    automatic.disabled = check.disabled = !!value.busy;
    automatic.checked = value.automatic;
    status.textContent = ({check:'正在检查新版本…',download:'正在下载安装包…',verify:'正在复核版本…'})[value.busy] || value.message;
    card.hidden = value.status !== 'available';
    if (!card.hidden) {
      $('#newVersion').textContent = '新版本 ' + value.versionName;
      $('#releaseNotes').textContent = value.notes;
      $('#updateSize').textContent = (value.apkBytes / 1048576).toFixed(1) + ' MB' +
        (down ? ' · ' + Math.min(100, Math.floor(100 * value.received / value.apkBytes)) + '%' : '');
      progress.hidden = !down;
      progress.max = value.apkBytes;
      progress.value = value.received;
      primary.disabled = !!value.busy && !down;
      primary.textContent = down ? '取消下载' : value.ready ? '确认安装' : '下载新版';
      skip.hidden = !!value.busy || value.ready || !value.notify;
    }
    clearTimeout(poll);
    if (value.busy) poll = setTimeout(load, 650);
  }

  async function load() {
    if (!current.isConnected) return;
    const seq = ++revision;
    try {
      const r = await fetch('/api/version');
      if (!r.ok) throw Error();
      const v = await r.json();
      if (!current.isConnected || revision !== seq) return;
      current.textContent = '当前版本 ' + v.versionName + '（' + v.versionCode + '）';
      if (!v.update) {
        status.textContent = '未能确认正式更新渠道。请保留当前应用，联系发布者。';
        return;
      }
      snapshot.textContent = v.backup ? '已保留上次更新前的本机数据库副本。' : '';
      showUpdateState(v.update);
      paint(v.update);
    } catch {
      if (current.isConnected) status.textContent = '暂时无法读取更新状态，请重新打开。';
    }
  }

  async function act(kind, options) {
    if (!next || !current.isConnected) return;
    ++revision;
    clearTimeout(poll);
    automatic.disabled = primary.disabled = skip.disabled = check.disabled = true;
    if (kind === 'check') status.textContent = '正在检查发布渠道…';
    if (kind === 'download') {
      status.textContent = '正在核对下载版本…';
      poll = setTimeout(load, 500);
    }
    try {
      const value = await updateRequest(kind, options);
      ++revision;
      skip.disabled = false;
      paint(value);
      if (kind === 'skip' && current.isConnected && !value.notify) {
        status.textContent = '本版不再提醒，仍可手动下载。';
      }
    } catch {
      if (!current.isConnected) return;
      await load();
      status.textContent = '操作未完成，请稍后重试。';
      skip.disabled = false;
    }
  }
  automatic.onchange = () => act('automatic', {enabled:automatic.checked});
  check.onclick = () => act('check');
  skip.onclick = () => act('skip', {code:next.versionCode});
  primary.onclick = () => {
    if (next.busy === 'download') return act('cancel');
    if (!next.ready) return act('download', {code:next.versionCode});
    window.WeibuUpdates.installDownloaded();
    paint({...next, busy:'verify'});
  };
  load();
}
