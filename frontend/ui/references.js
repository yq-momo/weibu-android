// The picker and the message composer share one reference representation.
// All free text in it is for display. Only the server can resolve a subject.
const MAX_REFERENCES = 30;
const refKey = r => {
  const kind = {pool:'action', group:'item', preference:'knowledge', date:'day', event:'calendar'}[r.type] || r.type;
  const id = kind === 'day' && r.date ? r.date : r.id;
  return kind + ':' + id;
};

const elementRef = el => ({
  id: el.dataset.ref, label: el.dataset.label, type: el.dataset.type,
  ...(businessSnapshot ? { revision: businessSnapshot.revision } : {}),
  ...(el.dataset.refDate ? { date: el.dataset.refDate } : {}),
  ...(el.dataset.refStart ? { startDate:el.dataset.refStart, endDate:el.dataset.refEnd } : {}),
});

function referenceKind(r) {
  const kind = {action:'行动', pool:'待办', group:'事项', item:'事项', date:'日期', day:'日期',
    calendar:'日程', event:'日程', knowledge:'理解', preference:'理解', period:'时段'}[r.type] || '引用';
  const m = /^(?:\d{4})-(\d\d)-(\d\d)$/.exec(r.date || '');
  return m && ['action','event','calendar'].includes(r.type) ? `${kind} ${+m[1]}/${+m[2]}` : kind;
}

// Offer the actual subjects in a day without nesting buttons inside the
// action being selected. A category, an inferred parent or a missing ID
// cannot become a reference.
function relatedSubjects(rows, today = false) {
  const subjects = new Map(rows.filter(t => t.groupId && t.groupTitle && !t.standalone)
    .map(t => [t.groupId,t.groupTitle]));
  if (!today && !subjects.size) return '';
  return `<div class="subject-shelf" aria-label="可引用的关联内容" role="group">
    ${today ? `<div ${ref('day:'+dateKey(0),dateLabel(0)+' · 当日安排','date',0)}>今天的安排</div>` : ''}
    ${[...subjects].map(([id,title]) =>
      `<div ${ref(id,title,'group')}><small>事项</small>${esc(title)}</div>`).join('')}
  </div>`;
}

function referenceStrip(host, refs, remove) {
  host.classList.remove('show-reference');
  host.innerHTML = refs.map((r,i) =>
    `<span class="chip"><button class="ref-label" aria-expanded="false" title="${esc(r.label)}">
      <small>${esc(referenceKind(r))}</small><span>${esc(r.label)}</span></button>
      <button data-remove="${i}" aria-label="移除引用 ${esc(r.label)}">${chatGlyph('close')}</button></span>`
  ).join('');
  host.querySelectorAll('.ref-label').forEach(button => button.onclick = () => {
    const on = button.getAttribute('aria-expanded') !== 'true';
    host.classList.toggle('show-reference',on);
    host.querySelectorAll('.ref-label').forEach(other =>
      other.setAttribute('aria-expanded', String(other === button && on)));
    button.scrollIntoView({block:'nearest', inline:'nearest'});
  });
  host.querySelectorAll('[data-remove]').forEach(button => button.onclick = e => {
    const i = +button.dataset.remove;
    remove(i);
    if (!e.detail) {
      const next = host.querySelectorAll('[data-remove]');
      (next[Math.min(i,next.length-1)] || (selection ? $('#fab') : $('#input')))?.focus({preventScroll:true});
    }
  });
}

function paintPicker(revealLast) {
  const tray = $('#picked');
  const refs = [...selected.values()];
  if (tray.painted && tray.painted.length === refs.length &&
      refs.every((r,i) => tray.painted[i] === r)) return;
  tray.painted = refs;
  referenceStrip(tray,refs,i => {
    selected.delete(refKey(refs[i]));
    updateSelection();
  });
  if (revealLast && refs.length) tray.scrollLeft = tray.scrollWidth;
}
