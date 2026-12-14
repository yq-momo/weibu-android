const wbToken = '__WEIBU_SESSION__';
const wbFetch = window.fetch.bind(window);
window.fetch = (input, opts = {}) => {
  const url = new URL(typeof input==='string'?input:input.url??String(input),location.href);
  if (url.origin === location.origin && url.pathname.startsWith('/api/')) {
    const headers = new Headers(opts.headers);
    headers.set('X-Weibu-Session', wbToken);
    return wbFetch(input, { ...opts, headers });
  }
  return wbFetch(input, opts);
};

// Only expose commands accepted by the manual HTTP route.
window.createWeibuDataAdapter = function (base = '/api', extensions = []) {
  const root = base.replace(/\/$/, '');
  return {
    commands: [
      'complete',
      'undoComplete',
      'capture',
      'captureContext',
      'editAction',
      'editItem',
      'createCalendar',
      'editCalendar',
      'cancelCalendar',
      'retireKnowledge',
      'setPlanningIntensity',
      'mindControls',
      'schedule',
      'unschedule',
      'moveUnit',
      'deleteAction',
      'resume',
      'reorderPlan',
      ...extensions,
    ],
    async read() {
      let r = await fetch(root + '/state', {
        headers: { Accept: 'application/json' },
        cache: 'no-store',
        credentials: 'same-origin',
      });
      if (!r.ok) throw Error('读取失败 (' + r.status + ')');
      return r.json();
    },
    async recordedWeek(end) {
      const response = await fetch(root + '/growth-week?end=' + encodeURIComponent(end), {
        cache:'no-store', credentials:'same-origin',
      });
      if (!response.ok) throw Error('暂时无法读取这一周');
      return response.json();
    },
    async estimateReference(request) {
      const response = await fetch(root + '/mind-reference', {
        method: 'POST', credentials:'same-origin', cache:'no-store',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(request),
      });
      return response.ok ? (await response.json()).estimate : null;
    },
    async commandStatus(opId) {
      const response = await fetch(root + '/command-status?opId=' + encodeURIComponent(opId), {
        cache: 'no-store', credentials: 'same-origin',
      });
      if (!response.ok) throw Error('未能读取操作回执');
      return response.json();
    },
    async command(cmd) {
      const {type, ...manual} = cmd;
      const controls = type === 'mindControls';
      let r = await fetch(root + (controls ? '/mind-controls' : '/command'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify(controls ? manual : cmd),
      });
      let v = await r.json();
      if (!r.ok || v.ok === false) throw Error(v.error || '提交失败 (' + r.status + ')');
      return v;
    },
  };
};
window.weibuDataAdapter = window.createWeibuDataAdapter();

// Pages can inspect connection settings without asking for the saved credential.
async function readModelConfig() {
  const response = await fetch('/api/model-config', {cache: 'no-store'});
  if (!response.ok) throw Error('未能读取 AI 连接设置');
  const {model, endpoint, readOnly, configured, configError} = await response.json();
  return {model, endpoint, readOnly, configured, configError};
}
