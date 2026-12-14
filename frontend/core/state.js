const $ = (s) => document.querySelector(s),
  esc = (s) =>
    String(s ?? '').replace(
      /[&<>"']/g,
      (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
    );
let businessSnapshot = null,
  businessBusy = false,
  businessError = '';
const date = (n = 0) => {
  let d = businessSnapshot?.today ? new Date(businessSnapshot.today + 'T12:00:00') : new Date();
  d.setDate(d.getDate() + n);
  return d;
};
const dateLabel = (n) => `${date(n).getMonth() + 1}月${date(n).getDate()}日`;
// The server is the only source of actions. Draft text lives in this WebView
// until it is accepted by the durable outbox.
const emptyUIState = () => ({
  tasks: [], messages: [], draft: '', draftRefs: [], draftContext: null, parkedDrafts: [],
  conversationId: 'main', conversationDrafts: new Map(), draftFiles: [],
});
let state = emptyUIState();
let page = 'today',
  planView = 'day',
  planDay = 0,
  planWeek = 0,
  selection = false,
  selected = new Map(),
  activeRefs = [],
  activeDialog = '',
  help = false,
  holdTimer = null,
  toastTimer;
const tasks = () => state.tasks;
const units = () => [
  ...new Set(
    tasks()
      .map((t) => t.unit)
      .filter(Boolean),
  ),
];
const completedUnits = () =>
  new Set(
    units().filter((u) =>
      tasks()
        .filter((t) => t.unit === u)
        .every((t) => t.done),
    ),
  );
const dateKey = (n) => {
  let d = date(n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const ref = (id, label, type = 'action', day = null) =>
  `data-ref="${esc(id)}" data-label="${esc(label)}" data-type="${esc(type)}"${day === null ? '' : ` data-ref-date="${dateKey(day)}"`}`;
const goalCount = () => businessSnapshot?.baselineCount || 0;
const goalMet = () => goalCount() > 0 && tasks().slice(0, goalCount()).every(t => t.done);
let future = {}, pool = [];
const planTasks = n => n === 0 ? tasks() : future[n] || [];
const dayEvents = n => businessSnapshot?.schedules[dateKey(n)] || [];
const intensityValues = { 轻松: 'low', 适中: 'medium', 进取: 'high' };
const intensityLabels = { low: '轻松', medium: '适中', high: '进取' };
const currentStrength = () => intensityLabels[businessSnapshot?.planningIntensity] ?? '未设置';

function businessClock() {
  const timeZone = businessSnapshot?.raw.timeZone || 'Asia/Shanghai';
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(new Date());
    const { year, month, day, hour, minute } = Object.fromEntries(parts.map(p => [p.type, p.value]));
    return { day: `${year}-${month}-${day}`, hour: (+hour % 24) + +minute/60 };
  } catch {
    const clock = new Date();
    return { day: businessSnapshot?.today || dateKey(0), hour: clock.getHours() + clock.getMinutes()/60 };
  }
}
