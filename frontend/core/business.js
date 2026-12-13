function applyBusiness(raw) {
  const next = projectBusiness(raw);
  // A failed request for an older revision can no longer be retried as written.
  if (businessSnapshot && next.revision !== businessSnapshot.revision) pendingOps.clear();
  businessSnapshot = next;
  state.tasks = next.tasks;
  future = next.future;
  pool = next.pool;
}
let businessReadEpoch = 0;
async function refreshBusiness(silent = false) {
  if (businessBusy) return;
  const epoch = ++businessReadEpoch;
  try {
    const raw = await window.weibuDataAdapter.read();
    if (epoch !== businessReadEpoch) return;
    businessError = '';
    if (businessSnapshot && JSON.stringify(raw?.state ?? raw) === JSON.stringify(businessSnapshot.raw)) {
      refreshGreeting();
      return;
    }
    applyBusiness(raw);
    renderUpdates();
  } catch (e) {
    if (epoch !== businessReadEpoch) return;
    businessError = e.message;
    if (!businessSnapshot) render();
    else if (!silent) notify('未能刷新数据：' + e.message);
  }
}
const pendingOps = new Map();
async function commandBusiness(type, payload) {
  if (!businessSnapshot || businessBusy) throw Error('请等待当前操作完成');
  const adapter = window.weibuDataAdapter;
  if (!adapter.commands?.includes(type)) throw Error('业务接口尚未开放此项修改');
  businessBusy = true;
  ++businessReadEpoch;
  const revision = businessSnapshot.revision,
    fingerprint = JSON.stringify([type, payload, revision]),
    opId =
      pendingOps.get(fingerprint) ??
      (globalThis.crypto?.randomUUID?.() ||
        'op-' + Date.now() + '-' + Math.random().toString(36).slice(2));
  pendingOps.set(fingerprint, opId);
  try {
    const result = await adapter.command({
      type,
      opId,
      expectedRevision: revision,
      ...payload,
    });
    const fresh = result?.state ?? (await adapter.read());
    applyBusiness(fresh);
    pendingOps.delete(fingerprint);
    return true;
  } catch (e) {
    try {
      // A receipt and its snapshot belong to the adapter that received the write.
      const receipt = await adapter.commandStatus?.(opId);
      if (receipt?.state) {
        applyBusiness(receipt.state);
        renderUpdates();
        if (receipt.committed === true) {
          pendingOps.delete(fingerprint);
          return true;
        }
      }
    } catch {}
    throw Error(e.message || '提交失败，未确认修改');
  } finally {
    businessBusy = false;
  }
}
window.weibuData = {
  refresh: refreshBusiness,
  revision: () => businessSnapshot?.revision,
  mount(adapter) {
    if (businessBusy) throw Error('有操作正在执行');
    if (activeDialog) closeSheet(true);
    window.weibuDataAdapter = adapter;
    businessSnapshot = null;
    state = emptyUIState();
    pendingOps.clear();
    selection = false;
    growthSelected = null;
    growthOpen.clear();
    businessError = '';
    future = {};
    pool = [];
    selected.clear();
    activeRefs = [];
    render();
    return refreshBusiness();
  },
};
function refreshGreeting() {
  const header = $('.greeting');
  if (header && +header.dataset.hour !== businessClock().hour) header.outerHTML = greeting();
}
const refreshOnResume = () => {
  if (!document.hidden && !businessBusy) refreshBusiness(true);
};
window.addEventListener('focus', refreshOnResume);
window.addEventListener('online', refreshOnResume);
document.addEventListener('visibilitychange', refreshOnResume);
setInterval(() => {
  if (document.hidden || businessBusy || !businessSnapshot) return;
  if (businessClock().day !== businessSnapshot.today) refreshBusiness(true);
  else refreshGreeting();
}, 60000);
