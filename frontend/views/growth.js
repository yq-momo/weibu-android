let growthEnter = false,
  growthOpen = new Set(),
  growthSelected = null;
function growthData() {
  return Array.from({length: 7}, (_, i) => {
    const day = dateKey(i - 6);
    const facts = businessSnapshot?.growth[day] || { p: null, a: null };
    return { ...facts, date: day };
  });
}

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
// Only earned records appear in the collection. The empty header uses a neutral sprout.
function growthCollection(awards) {
  return (
    [...achievementSeries].sort((a,b) => (a.id === 'bloom') - (b.id === 'bloom'))
      .map((s) => {
        const entries = awards.filter((x) => x.kind === s.id).sort((a, b) => a.level - b.level);
        if (!entries.length) return '';
        return `<section class="collection-series"><h4>${s.name}<small>${entries.length} 枚</small></h4>
          <div class="collection-shelf">${entries.map(keepsake).join('')}</div></section>`;
      })
      .join('') || '<p class="growth-empty">值得纪念的时刻，将慢慢收藏在这里。</p>'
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
// One column per civil day, one fold per verified unit. The date seeds
// the spacing, not the amount of work. No object is drawn for unknown days.
function riverDay(facts, index) {
  const seed = riverSeed(facts.date);
  const n = Math.min(8, facts.a || 0);
  const lanes = [3, 1, 6, 4, 0, 7, 2, 5];
  const wakes = [];
  const vessels = Array.from({ length:n }, (_, j) => {
    const id = facts.completed?.[j]?.id || facts.date + '-' + j;
    const lane = seed % 2 ? lanes[j] : 7-lanes[j];
    const phase = (seed >>> (j + 1)) % 11;
    const x = (lane % 2 ? 42 : 58) + phase - 5;
    const y = 7 + lane * 12.3 + (n < 4 ? ((seed >>> 2) % 7 - 3) * 1.65 : 0);
    wakes.push({x, y});
    const width = 43 + y * .24;
    return `<span data-action-leaf="${j}">${paperBoat(id,x,y,width,(index * 46 + j * 61))}</span>`;
  }).join('');
  // Draw a glint underneath the selected group from its date up to
  // the farthest boat. Ordering here is spatial, not a time series.
  const glint = wakes.sort((a,b) => b.y-a.y).map(p => `L${p.x} ${p.y}`).join(' ');
  const guide = glint ? `<svg class="water-thread" viewBox="0 0 100 100" preserveAspectRatio="none"
      aria-hidden="true"><path d="M50 107 ${glint}" vector-effect="non-scaling-stroke"/></svg>` : '';
  const active = growthSelected === facts.date;
  const d = date(index-6);
  const label = facts.a == null ? '无记录' : `完成 ${facts.a} 个行动单元${facts.goal ? '，达到基本目标' : ''}`;
  return `<button class="river-day${active ? ' active' : ''}${facts.goal ? ' met' : ''}" data-grow-day="${index}"
      aria-pressed="${active}" aria-label="${dateLabel(index-6)}，${label}">
    <span class="berths">${guide}${vessels}</span>
    <span class="river-date">${index === 6 ? '今' : d.getDate()}</span>
  </button>`;
}

function dailyMemory(facts, index) {
  const list = (facts.completed || []).map(unit => {
    if (!unit.actions.length) return '';
    return `<li>${unit.actions.map(t => esc(t.title)).join('、')}</li>`;
  }).join('');
  const date = dateLabel(index - 6);
  const count = facts.a == null ? '暂无行动记录' : `完成 ${facts.a} 个行动单元`;
  return `<div class="memory-head">
      <div><h3>${date}${facts.goal ? targetSeal() : ''}</h3><p>${count}</p></div>
      ${letterButton(index)}
    </div>
    ${list ? `<ul class="remembered">${list}</ul>` : ''}
    <button class="memory-talk" data-look-back="${index}"${selection ? ' disabled' : ''}>
      ${icon('ai',18)}和微步回看这一天</button>`;
}

function selectGrowthDay(index, keep = false) {
  const facts = growthData()[index];
  if (!facts || selection) return;
  growthSelected = !keep && growthSelected === facts.date ? null : facts.date;
  document.querySelectorAll('[data-grow-day]').forEach(el => {
    const active = growthSelected !== null && +el.dataset.growDay === index;
    el.classList.toggle('active', active);
    el.setAttribute('aria-pressed', String(active));
  });
  const detail = $('#daydetail');
  $('.river-dates').classList.toggle('tracing', growthSelected !== null);
  detail.hidden = growthSelected === null;
  detail.innerHTML = detail.hidden ? '' : dailyMemory(facts,index);
  $('.garden-note').hidden = !detail.hidden;
  if (!detail.hidden) bindLetterLink();
  $('.revisit-point').innerHTML = lastStep(reviewStartingPoint());
  if (!detail.hidden && !reducedMotion() && !keep && detail.animate)
    detail.animate([{opacity:.55, transform:'translateY(-6px)'}, {opacity:1,transform:'none'}],
      {duration:230,easing:'cubic-bezier(.23,.77,.24,1)'});
}

function bindMemories() {
  const area = $('.river-dates');
  if (!area) return;
  bindScrub(area,7,i => selectGrowthDay(i,true), e => {
    const day = e.target.closest('[data-grow-day]');
    if (day) selectGrowthDay(+day.dataset.growDay);
  });
  $('#daydetail').onclick = e => {
    const button = e.target.closest('[data-look-back]');
    if (!button || selection) return;
    reviewDate(dateKey(+button.dataset.lookBack-6));
  };
}

function garden(days) {
  const index = days.findIndex(d => d.date === growthSelected);
  const haveBoats = days.some(d => d.a > 0);
  const haveSeal = days.some(d => d.goal);
  const animate = growthEnter;
  growthEnter = false;
  return `<section class="garden growth-garden${animate ? ' grow-enter' : ''}">
    <div class="river-scene">
      <div class="river-dates${index >= 0 ? ' tracing' : ''}" role="group" aria-label="最近七天的行动记录，轻点日期回看">
        ${days.map(riverDay).join('')}
      </div>
    </div>
    <div id="daydetail" class="growth-detail" aria-live="polite"${index < 0 ? ' hidden' : ''}>
      ${index < 0 ? '' : dailyMemory(days[index],index)}</div>
    <p class="garden-note"${index < 0 ? '' : ' hidden'}>${haveBoats ?
      `轻划水面，回看每一天${haveSeal ? '<span class="gold-legend">基本目标已达成</span>' : ''}` :
      '每完成一个行动单元，就有一叶纸船入水。'}</p>
  </section>`;
}

// The page is readable before anything is opened. These secondary folds
// expose the archive, the alternative starting points and the collaboration tools.
function moreGrowth(id, label, content, suffix = '') {
  return `<details class="growth-more growth-${id}" data-growth-panel="${id}"${growthOpen.has(id) ? ' open' : ''}>
    <summary>${esc(label)}${suffix}${icon('down',16)}</summary>
    <div class="growth-expanded">${content}</div>
  </details>`;
}

function collectionChapter(awards) {
  const more = awards.length ? moreGrowth('award','翻看收藏',growthCollection(awards),
    `<small>${awards.length} 枚</small>`) : '';
  return `<section class="anthology"><h2>值得纪念</h2>
    ${frontispiece(awards[0])}${more}
  </section>`;
}

// A deliberate date selection also selects the subject of the invitation.
// Never substitute a different date for an unrecorded or quiet day.
function reviewStartingPoint() {
  const days = growthData().reverse();
  const chosen = days.find(d => d.date === growthSelected);
  for (const facts of (chosen ? [chosen] : days)) {
    const unit = letterEntries(facts).reverse().find(u => u.actions.length && u.actions.length <= 30);
    if (unit) return { date:facts.date, unit };
  }
  return null;
}
function lastStep(point) {
  if (!point) {
    const index = growthData().findIndex(d => d.date === growthSelected);
    return `<button class="begin-review" ${index >= 0 ? `data-revisit="${index}"` : 'data-revisit-week'}>
      <span>${index >= 0 ? dateLabel(index-6)+'，' : '这一周，'}有什么想和微步聊聊的？</span>
      <strong>${index >= 0 ? '回看这一天' : '回看这一周'}${icon('arrow',16)}</strong></button>`;
  }
  const label = point.unit.actions.map(a => a.title).join('、');
  const when = dateLabel(growthData().findIndex(d => d.date === point.date)-6);
  return `<button class="begin-review" data-review-last>
    <small>${when} · 你完成了</small>
    <span>${esc(label)}</span>
    <em>这一步，有什么做法想留给下一次？</em>
    <strong>和微步聊聊这一步${icon('arrow',16)}</strong>
  </button>`;
}
function reflectionChapter() {
  const choices = reviewChoices.map(([key, label]) => `
    <button class="growth-choice" data-review-kind="${key}">${label}${icon('arrow', 16)}</button>`).join('');
  return `<section class="reflection-page">
    <h2>回看与反思</h2>${carrier()}
    <div class="revisit-point">${lastStep(reviewStartingPoint())}</div>
    ${moreGrowth('review','换个角度回看',choices)}
  </section>`;
}
function reviewStep(e) {
  if (selection) return;
  const b = e.target.closest('button');
  if (!b) return;
  if (b.hasAttribute('data-revisit')) return reviewDate(dateKey(+b.dataset.revisit - 6));
  if (b.hasAttribute('data-revisit-week'))
    return growthChat([], '我想回看最近这一周。', {type:'review',kind:'period',
      suggestedRange:{startDate:dateKey(-6),endDate:dateKey(0)}});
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
function knowledgeScope(key) {
  return new Map([['planning','规划'],['plan','规划'],['intake','记录事项'],['communicate','交流'],
    ['review','复盘'],['decompose','行动拆解']]).get(key) || key;
}
function knowledgeDate(value) {
  const stamp = new Date(value);
  if (!Number.isFinite(stamp.getTime())) return '';
  try {
    return new Intl.DateTimeFormat('zh-CN', {year:'numeric',month:'long',day:'numeric',
      timeZone:businessSnapshot.raw.timeZone || 'Asia/Shanghai'}).format(stamp) + ' 更新';
  } catch { return ''; }
}
function preferenceCard(pref) {
  const label = pref.title || pref.text || '';
  const manual = ['用户直接修改','用户直接编辑'].includes(pref.evidence);
  const reason = pref.evidence && !manual ?
    `<p class="preference-evidence"><span>这样理解的依据</span>${esc(pref.evidence)}</p>` : '';
  return `<article class="growth-pref" ${ref(pref.id, label, 'preference')}>
    <div class="pref-source">
      <span class="preference-origin${pref.source === 'inferred' ? ' inference' : ''}">${preferenceSource(pref)}</span>
      ${pref.changedAt ? `<time>${esc(knowledgeDate(pref.changedAt))}</time>` : ''}
    </div>
    <h3>${esc(label)}</h3>
    ${reason}
    ${pref.strategy ? `<p class="preference-evidence"><span>规划时，微步会这样做</span>${esc(pref.strategy)}</p>` : ''}
    <div class="knowledge-end">
      <button class="growth-pref-action" data-correct-pref="${esc(pref.id)}">纠正这条理解 ${icon('arrow',15)}</button>
      ${pref.scope && pref.scope !== 'all' ? `<small>用于${esc(knowledgeScope(pref.scope))}</small>` : ''}
    </div>
  </article>`;
}

function knowledgeChapter(prefs) {
  const leading = prefs.length ? preferenceCard(prefs[0]) :
    '<p class="growth-empty">你可以告诉微步，哪些习惯对你很重要。以后，也可以随时改口。</p>';
  const label = prefs.length > 1 ? `另有 ${prefs.length - 1} 条理解 · 补充与自省` : '补充理解与微步自省';
  const more = `${prefs.slice(1).map(preferenceCard).join('')}
    <p class="mutual">你可以补充自己的想法，也可以请微步回看它的协作方式。</p>
    <div class="growth-understand-actions">
      <button type="button" class="growth-choice growth-define" id="growthDefine"><span>补充与纠正</span></button>
      <button type="button" class="growth-choice growth-define" id="collaborationReflection"><span>微步自省</span></button>
    </div>`;
  return `<section class="read-together"><h2>渐渐懂你</h2>
    ${leading}${moreGrowth('understand',label,more)}
  </section>`;
}

function growth() {
  return `<div class="growth-r25">
    <header class="page-head growth-head">
      <h1>生长</h1>
      <div class="garden-title"><h2>最近七天</h2><time>${dateRange(-6,0)}</time></div>
      <button id="settings" class="settings-control" aria-label="设置">${icon('settings',23)}</button>
    </header>
    ${garden(growthData())}
    ${collectionChapter(growthAwards())}
    ${reflectionChapter()}
    ${knowledgeChapter(businessSnapshot.preferences)}
  </div>`;
}
