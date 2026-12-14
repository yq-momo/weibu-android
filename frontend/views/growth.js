let growthEnter = false,
  growthOpen = new Set(),
  growthSelected = null;

// The service awards milestones. The client supplies their names and illustrations only.
const achievementSeries = [
  {
    id: 'bloom',
    name: '花开',
    metric: '完整完成',
    levels: [
      [1, '一日花开'],
      [5, '五日芳菲'],
      [15, '花满枝头'],
      [40, '繁花似锦'],
      [7, '七日花期', 'streak'],
    ],
  },
  {
    id: 'action',
    name: '步履',
    metric: '累计行动日',
    levels: [
      [1, '初次破土'],
      [5, '渐成节奏'],
      [14, '行有足迹'],
      [30, '积步成径'],
      [90, '四时长行'],
    ],
  },
  {
    id: 'baseline',
    name: '扎根',
    metric: '累计保底达标日',
    levels: [
      [3, '稳稳扎根'],
      [10, '根深叶茂'],
      [25, '深耕不辍'],
      [60, '根深成荫'],
    ],
  },
  {
    id: 'restart',
    name: '归来',
    metric: '一次恢复后的行动日',
    levels: [
      [1, '重新出发'],
      [3, '归来有路'],
      [7, '向前如初'],
    ],
  },
];
const achievementWords = {
  action: '每一步，都让自己的道路更清晰。',
  bloom: '记下这些恰好做完了的日子。',
  baseline: '重要的事情，正在一点点扎实推进。',
  restart: '重新开始之后，你也在慢慢找回自己的节奏。',
};
function growthAwards() {
  const known = new Map(
    achievementSeries.flatMap((s) =>
      s.levels.map(([t, n, m], i) => [
        s.id + ':r30:' + (m === 'streak' ? 'streak' : i + 1),
        { kind: s.id, level: i + 1, name: n },
      ]),
    ),
  );
  const saved = (businessSnapshot?.achievements || [])
    .filter(
      (x) =>
        x.ruleVersion === 'r30.1' &&
        known.has(x.id) &&
        typeof x.date === 'string' && /^\d{4}-\d\d-\d\d$/.test(x.date) &&
        x.date <= dateKey(0) &&
        Array.isArray(x.evidenceDates) &&
        typeof x.evidence === 'string',
    )
    .map((x) => ({ ...x, ...known.get(x.id), words: achievementWords[known.get(x.id).kind] }));
  return [...new Map(saved.map((x) => [x.id, x])).values()].sort(
    (a, b) => b.date.localeCompare(a.date) ||
      (a.kind === 'bloom') - (b.kind === 'bloom') || b.level - a.level || a.id.localeCompare(b.id),
  );
}
// Global feedback observes confirmed snapshots; no initial backfill, no duplicate animation in a session.
let achievementSeen = null,
  achievementCelebrated = new Set(),
  achievementScope = null,
  achievementTimer;
function syncAchievementFeedback() {
  if (!businessSnapshot) return;
  const scope = window.weibuDataAdapter;
  if (scope !== achievementScope) {
    achievementScope = scope;
    achievementSeen = null;
    achievementCelebrated = new Set();
    document.querySelector('.achievement-toast')?.remove();
  }
  const current = growthAwards(),
    ids = new Set(current.map((x) => x.id));
  if (achievementSeen === null) {
    achievementSeen = ids;
    return;
  }
  const fresh = current.filter(
    (x) => !achievementSeen.has(x.id) && !achievementCelebrated.has(x.id),
  );
  achievementSeen = ids;
  if (!fresh.length) return;
  fresh.forEach((x) => achievementCelebrated.add(x.id));
  const x = fresh[0];
  document.querySelector('.achievement-toast')?.remove();
  const el = document.createElement('aside');
  el.className = 'achievement-toast';
  el.setAttribute('role', 'status');
  el.innerHTML = `${growthMedal(x.kind, x.level)}<div><small>值得纪念${fresh.length > 1 ? ' · ' + fresh.length + ' 枚' : ''}</small><strong>${esc(x.name)}</strong><span>${esc(x.words)}</span></div><button aria-label="关闭成就提示">${chatGlyph("close")}</button>`;
  document.body.append(el);
  el.querySelector('button').onclick = () => el.remove();
  clearTimeout(achievementTimer);
  achievementTimer = setTimeout(() => el.remove(), 5200);
}
const reviewChoices = [
  ['period', '一段时间的行动与进展', '我想复盘最近一段时间的行动与进展。'],
  ['task', '一件事情的处理过程', '我想复盘一件事情的处理过程。'],
  ['state', '自己的状态与应对方式', '我想复盘近期的状态变化、采取的措施及实际效果。'],
  ['free', '其他值得反思的事情', '我想和你一起复盘一件事情。'],
];
function growthChat(refs, prompt, entry = null) {
  openChat(refs, prompt, entry);
}

function moreGrowth(id, label, content, suffix = '') {
  return `<details class="growth-more growth-${id}" data-growth-panel="${id}"${growthOpen.has(id) ? ' open' : ''}>
    <summary>${esc(label)}${suffix}${icon('down',16)}</summary>
    <div class="growth-expanded">${content}</div>
  </details>`;
}

function collectionChapter(awards) {
  const picked = awards.find(x=>x.id===currentPiece) || awards[0];
  const shelf = awards.length < 2 ? '' :
    `<div class="collection-rail" role="group" aria-label="已收藏的纪念">
      ${awards.map(x=>keepsake(x,x.id===picked.id)).join('')}
    </div>`;
  return `<section class="anthology">
    <h2>值得纪念</h2>
    ${frontispiece(picked)}${shelf}
  </section>`;
}

// A deliberate date selection also selects the subject of the invitation.
// Never substitute a different date for an unrecorded or quiet day.
function reviewStartingPoint() {
  const days = growthData(growthReach).reverse();
  const chosen = days.find(d => d.date === growthSelected);
  for (const facts of (chosen ? [chosen] : days)) {
    const unit = letterEntries(facts).reverse().find(u => u.actions.length && u.actions.length <= 30);
    if (unit) return { date:facts.date, unit };
  }
  return null;
}
function lastStep(point) {
  if (!point) {
    const index = growthData(growthReach).findIndex(d => d.date === growthSelected);
    return `<button class="begin-review" ${index >= 0 ? `data-revisit="${index}"` : 'data-revisit-week'}>
      <span>${index >= 0 ? dateLabel(growthReach+index-6)+'，' : '这一周，'}有什么想和微步聊聊的？</span>
      <strong>${icon('ai',19)}${index >= 0 ? '回看这一天' : '回看这一周'}</strong></button>`;
  }
  const label = point.unit.actions.map(a => a.title).join('、');
  const when = dateLabel(offsetOf(point.date));
  return `<button class="begin-review" data-review-last>
     <small>${when} · 你完成了</small>
    <span>${esc(label)}</span>
    <em>这一步，有什么做法想留给下一次？</em>
    <strong>${icon('ai',19)}回看这一步</strong>
  </button>`;
}
function reedWash() {
  return '<div class="river-reeds" aria-hidden="true"></div>';
}
function reflectionChapter() {
  const labels = ['一段时间','一件事','身心状态','随心聊'];
  const choices = reviewChoices.map(([key,label],i) =>
    `<button class="growth-choice" data-review-kind="${key}" aria-label="复盘${label}">${labels[i]}</button>`).join('');
  return `<section class="reflection-page">
    ${reedWash()}${carrier()}
    <h2>回看与反思</h2>
    <div class="revisit-point">${lastStep(reviewStartingPoint())}</div>
    <div class="review-choices" role="group" aria-label="其他复盘方式">${choices}</div>
  </section>`;
}
function reviewStep(e) {
  if (selection) return;
  const b = e.target.closest('button');
  if (!b) return;
  if (b.hasAttribute('data-revisit')) return reviewDate(dateKey(growthReach + +b.dataset.revisit - 6));
  if (b.hasAttribute('data-revisit-week'))
    return growthChat([], '我想回看'+weekLabel(growthReach)+'的行动。', {type:'review',kind:'period',
      suggestedRange:{startDate:dateKey(growthReach-6),endDate:dateKey(growthReach)}});
  const point = reviewStartingPoint();
  if (!point || !b.hasAttribute('data-review-last')) return;
  const refs = point.unit.actions.map(a => ({type:'action',id:a.id,label:a.title,
    date:point.date,revision:businessSnapshot.revision}));
  growthChat(refs,'我想复盘这一步，看看有哪些做法可以留到下一次。',{type:'review',kind:'task'});
}
function preferenceSource(pref) {
  if (pref.confirmed && pref.source !== 'inferred') return '你已确认';
  switch (pref.source) {
    case 'user_stated': return '你说过';
    case 'user_confirmed': return '你已确认';
    case 'inferred': return '微步推测，待你核实';
    default: return '来源待核实';
  }
}
function knowledgeDate(value) {
  const stamp = new Date(value);
  if (!Number.isFinite(stamp.getTime())) return '';
  try {
    return new Intl.DateTimeFormat('zh-CN', {year:'numeric',month:'long',day:'numeric',
      timeZone:businessSnapshot.raw.timeZone || 'Asia/Shanghai'}).format(stamp) + ' 更新';
  } catch { return ''; }
}
function preferenceScope(value) {
  if (value==='all') return '全局';
  if (value==='planning') return '规划';
  return value || '';
}
function preferenceEnd(value) {
  if (!value) return '';
  const point=new Date(value), zone=businessSnapshot?.raw?.timeZone;
  if (zone && Number.isFinite(+point) && /(?:Z|[+-]\d\d:\d\d)$/.test(value)) {
    try {
      const stamp=new Intl.DateTimeFormat('zh-CN',{
        timeZone:zone,year:'numeric',month:'long',day:'numeric',
        hour:'2-digit',minute:'2-digit',hourCycle:'h23',
      }).format(point);
      return '失效时间 '+stamp;
    } catch {} // Preserve the UTC offset if an old WebView lacks this timezone.
  }
  const stamp = String(value).replace('T',' ').replace(/:00(?:\.0+)?([+-]\d\d:\d\d|Z)$/, ' $1');
  return '失效时间 '+stamp.replace(/ ([+-]\d\d:\d\d)$/,' UTC$1').replace(/ Z$/,' UTC');
}
function preferenceMeta(pref) {
  return [preferenceScope(pref.scope),pref.version && '第 '+pref.version+' 版',
    preferenceEnd(pref.validUntil)].filter(Boolean).join(' · ');
}
function preferenceCard(pref) {
  const label = pref.title || pref.text || '';
  const manual = ['用户直接修改','用户直接编辑'].includes(pref.evidence);
  const reason = pref.evidence && !manual ?
    `<p class="preference-evidence"><span>这样理解的依据</span>${esc(pref.evidence)}</p>` : '';
  return `<article class="growth-pref" ${ref(pref.id, label, 'preference')}>
    <div class="pref-source">
      <span class="preference-origin${pref.source === 'inferred' ? ' inference' : ''}">${preferenceSource(pref)}</span>
    </div>
    <h3>${esc(label)}</h3>
    ${preferenceMeta(pref) ? `<p class="pref-scope">${esc(preferenceMeta(pref))}</p>` : ''}
    ${reason}
    ${pref.strategy ? `<p class="preference-evidence"><span>规划时，微步会这样做</span>${esc(pref.strategy)}</p>` : ''}
    <div class="knowledge-end">
      ${pref.changedAt ? `<time>${esc(knowledgeDate(pref.changedAt))}</time>` : ''}
      <button class="growth-pref-action" data-correct-pref="${esc(pref.id)}">${icon('edit',16)}纠正这条理解</button>
    </div>
  </article>`;
}

function knowledgeChapter(prefs) {
  const leading = prefs.length ? preferenceCard(prefs[0]) :
    '<p class="growth-empty">你可以告诉微步，哪些习惯对你很重要。以后，也可以随时改口。</p>';
  const more = prefs.length > 1 ? moreGrowth('understand',`还有 ${prefs.length-1} 条理解`,
    prefs.slice(1).map(preferenceCard).join('')) : '';
  return `<section class="read-together"><h2>渐渐懂你</h2>
    ${leading}${more}
    <div class="growth-understand-actions">
      <button class="growth-choice" id="growthDefine">${icon('add',16)}补充理解</button>
      <button class="growth-choice" id="collaborationReflection">${icon('crossing',20)}微步自省</button>
    </div>
  </section>`;
}

function growth() {
  if (!validReach(growthReach)) {
    growthReach = 0;
    growthSelected = null;
  }
  return `<div class="growth-r25">
    <h1 class="sr-only">生长</h1>
    <div class="river-cover">
      ${garden(growthData(growthReach))}
      <button id="settings" class="settings-control" aria-label="设置">${icon('settings',21)}</button>
    </div>
    ${collectionChapter(growthAwards())}
    ${reflectionChapter()}
    ${knowledgeChapter(businessSnapshot.preferences)}
  </div>`;
}
