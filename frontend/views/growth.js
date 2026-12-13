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
  bloom: '把计划里的事情，变成真实的结果。',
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
        typeof x.date === 'string' &&
        x.date <= dateKey(0) &&
        Array.isArray(x.evidenceDates) &&
        typeof x.evidence === 'string',
    )
    .map((x) => ({ ...x, ...known.get(x.id), words: achievementWords[known.get(x.id).kind] }));
  return [...new Map(saved.map((x) => [x.id, x])).values()].sort(
    (a, b) => b.date.localeCompare(a.date) || b.level - a.level || a.id.localeCompare(b.id),
  );
}
// Only earned records appear in the collection. The empty header uses a neutral sprout.
function growthCollection(awards) {
  return (
    achievementSeries
      .map((s) => {
        const entries = awards.filter((x) => x.kind === s.id).sort((a, b) => a.level - b.level);
        if (!entries.length) return '';
        return `<section class="collection-series"><h4>${s.name}<small>${entries.length} 枚</small></h4><div class="collection-shelf">${entries.map((x) => `<details class="collection-item"><summary aria-label="${esc(x.name)}，查看获得依据">${growthMedal(x.kind, x.level)}<span>${esc(x.name)}</span></summary><div class="collection-fact"><time>${esc(x.date)}</time><p>${esc(x.evidence)}</p><p>${esc(x.words)}</p></div></details>`).join('')}</div></section>`;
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
// Botanical SVG uses asymmetric blades, vein branching, petioles, seeded variation and shared unit semantics.
// R27 botanical grammar: stable date-seeded silhouettes, one leaf per completed unit.
function growthPlant(x, i) {
  const X = 25 + 50 * i,
    base = 139,
    a = x.a,
    n = Number.isInteger(a) && a > 0 ? Math.min(a, 8) : 0,
    delay = i * 42;
  // Ornament, not botanical simulation: equal-area leaves, alternating visual rhythm.
  const seed = Array.from(x.date || String(i)).reduce(
      (v, c) => (v * 31 + c.charCodeAt(0)) >>> 0,
      17,
    ),
    r = (k) => (((seed >>> ((k % 5) * 5)) + k * 67) % 101) / 100;
  const h = 18 + n * 12.2,
    bend = (i % 2 ? 1 : -1) * (2 + r(2) * 4),
    side0 = seed % 2 ? 1 : -1,
    offsets = [0, 0.18, -0.09, 0.12, -0.15, 0.07, -0.08, 0.11],
    positions = Array.from({ length: n }, (_, k) => (k + 1 + offsets[(k + i) % 8]) / (n + 1));
  const stemX = (t) => X + 4 * bend * t * (1 - t),
    stemY = (t) => base - h * t;
  let shape = '';
  if (n) {
    const tEnd = x.all === true ? 1 : positions[n - 1];
    const top = stemY(tEnd),
      endX = stemX(tEnd);
    shape = `<path class="grow-stem" style="--delay:${delay}ms" pathLength="1" d="M${X} ${base} Q${X + 2 * bend * tEnd} ${(base + top) / 2} ${endX} ${top}" stroke="#557d64" stroke-width="1.55" fill="none" stroke-linecap="round"/>`;
    const blades = [
      'M0 0C2-7 10-13 19-12C16-4 8 2 0 0Z',
      'M0 0C4-9 12-11 19-9C16-1 6 3 0 0Z',
      'M0 0C1-8 9-12 18-14C18-5 9 3 0 0Z',
    ];
    for (let k = 0; k < n; k++) {
      const t = positions[k],
        xx = stemX(t),
        yy = stemY(t),
        side = side0 * (k % 2 ? -1 : 1),
        angle = [-14, 7, -5, 15, -9, 3, 12, -11][(k + i * 2) % 8] + (x.goal ? 4 : 0),
        scale = [0.94, 1.04, 0.98, 1.02][(k + i) % 4];
      shape += `<g transform="translate(${xx.toFixed(2)} ${yy.toFixed(2)}) scale(${side * scale} ${scale}) rotate(${angle})"><g class="grow-leaf" data-action-leaf="${k}" style="--delay:${delay + 155 + k * 67}ms"><path d="${blades[(k + i) % 3]}" fill="${['#278069', '#82ad79', '#367665'][(k + i * 2) % 3]}"/></g></g>`;
    }
    if (x.all === true) {
      shape += `<g transform="translate(${endX} ${top}) rotate(${i % 2 ? 12 : -8})"><g class="grow-leaf" style="--delay:${delay + 270 + n * 67}ms">${Array.from({ length: 5 }, (_, j) => `<path d="M0 0Q-7 -3 -5 -9Q-1 -12 3 -10Q8 -5 0 0Z" transform="rotate(${j * 72})" fill="${j % 2 ? '#f0a561' : '#dd7645'}"/>`).join('')}<circle r="2.6" fill="#f8f3df"/></g></g>`;
    }
  } else
    shape =
      a === 0
        ? `<ellipse class="grow-leaf" style="--delay:${delay}ms" cx="${X}" cy="${base - 1}" rx="3.1" ry="1.6" fill="#b5a07b"/>`
        : `<path d="M${X - 3} ${base - 1}h6" stroke="#b4b7ab" stroke-dasharray="1 2" stroke-linecap="round"/>`;
  const d = date(i - 6),
    monthChange = i > 0 && d.getDate() === 1;
  return `<g class="plant-day${growthSelected === x.date ? ' active' : ''}" aria-pressed="${growthSelected === x.date}" data-grow-day="${i}" tabindex="0" role="button" aria-label="${dateLabel(i - 6)} ${a === null ? '无记录' : `实际完成 ${a} 个行动单元`}"><rect x="${X - 25}" y="0" width="50" height="166" fill="transparent"/><ellipse class="plant-select" cx="${X}" cy="${base + 1}" rx="17" ry="3.6" fill="#d8e2ce"/>${shape}<text x="${X}" y="158" font-size="${monthChange ? 10 : 12}" fill="${i === 6 ? '#115b4c' : '#4e635e'}" text-anchor="middle">${monthChange ? d.getMonth() + 1 + '月' : ''}${d.getDate()}日</text></g>`;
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
function dayRecord(facts, index) {
  const label = dateLabel(index - 6);
  if (facts.a === null) return label + ' · 暂无行动记录';
  const plan = facts.p === null ? '计划数未知' : '计划 ' + facts.p + ' 个';
  return `${label} · 完成 ${facts.a} 个行动单元 · ${plan}`;
}
function selectGrowthDay(index) {
  const facts = growthData()[index];
  growthSelected = growthSelected === facts.date ? null : facts.date;
  document.querySelectorAll('[data-grow-day]').forEach(el => {
    const active = growthSelected !== null && +el.dataset.growDay === index;
    el.classList.toggle('active', active);
    el.setAttribute('aria-pressed', String(active));
  });
  const detail = $('#daydetail');
  detail.hidden = growthSelected === null;
  detail.textContent = detail.hidden ? '' : dayRecord(facts, index);
}
function garden(days) {
  const index = days.findIndex(d => d.date === growthSelected);
  const tallest = Math.min(8, Math.max(...days.map(d => d.a || 0)));
  const top = Math.max(0, Math.min(57, 103 - tallest * 13));
  const hasRecords = days.some(d => d.a > 0);
  const animate = growthEnter;
  growthEnter = false;
  return `<section class="garden growth-garden${animate ? ' grow-enter' : ''}">
    <div class="garden-title"><h2>最近七天</h2><time>${dateRange(-6,0)}</time></div>
    <svg viewBox="0 ${top} 350 ${169 - top}" role="group" aria-label="最近七天的真实行动叶片">
      <path d="M2 139Q44 137 88 139T175 139T263 139T348 139" fill="none" stroke="#88a79d"/>
      ${days.map(growthPlant).join('')}
    </svg>
    <p id="daydetail" class="growth-detail" role="status"${index < 0 ? ' hidden' : ''}>${index < 0 ? '' : dayRecord(days[index], index)}</p>
    <p class="garden-note">${hasRecords ? '每完成一个行动单元，长出一片叶子。' : '有了完成记录，这里就会长出叶子。'}</p>
  </section>`;
}

function growthPanel(id, art, title, detail, content) {
  return `<details class="disclosure growth-${id}" data-growth-panel="${id}"${growthOpen.has(id) ? ' open' : ''}>
    <summary>
      ${art}
      <div class="summary-body"><h3>${esc(title)}</h3>${detail ? `<p>${esc(detail)}</p>` : ''}</div>
      <span class="chev">${icon('down',18)}</span>
    </summary>
    <div class="growth-expanded">${content}</div>
  </details>`;
}

function preferenceSource(pref) {
  switch (pref.source) {
    case 'user_stated': return '你说过';
    case 'user_confirmed': return '你已确认';
    case 'inferred': return '微步推测，待你核实';
    default: return '来源待核实';
  }
}
function preferenceCard(pref) {
  const label = pref.title || pref.text || '';
  return `<div class="growth-pref" ${ref(pref.id, label, 'preference')}>
    <div class="preference-origin${pref.source === 'inferred' ? ' inference' : ''}">${preferenceSource(pref)}</div>
    <h4>${esc(label)}</h4>
    ${pref.evidence ? `<p>${esc(pref.evidence)}</p>` : ''}
    ${pref.strategy ? `<small>个性化规划</small><p>${esc(pref.strategy)}</p>` : ''}
    <button class="growth-pref-action" data-correct-pref="${esc(pref.id)}">纠正理解 ${icon('arrow', 15)}</button>
  </div>`;
}

function growth() {
  const awards = growthAwards();
  const top = awards[0];
  const prefs = businessSnapshot.preferences;
  const review = reviewChoices.map(([key, label]) => `
    <button class="growth-choice" data-review-kind="${key}">${label}${icon('arrow', 16)}</button>`).join('');
  const knowledge = `${prefs.map(preferenceCard).join('') || '<p class="growth-empty">暂无个人认知记录。</p>'}
    <div class="growth-understand-actions">
      <button type="button" class="growth-choice growth-define" id="growthDefine"><span>补充与纠正</span></button>
      <button type="button" class="growth-choice growth-define" id="collaborationReflection"><span>微步自省</span></button>
    </div>`;
  return `<div class="growth-r25">
    <header class="page-head growth-head">
      <h1>生长</h1>
      <button id="settings" class="settings-control" aria-label="设置">${icon('settings',23)}</button>
    </header>
    ${garden(growthData())}
    ${growthPanel('award', growthMedal(top?.kind || 'default', top?.level || 1), '值得纪念',
        top ? top.name + ' · ' + top.evidence : '成就会收藏在这里。', growthCollection(awards))}
    ${growthPanel('review', icon('book',26), '回看与反思', '', review)}
    ${growthPanel('understand', icon('growth',26), '渐渐懂你', prefs.length ? preferenceSource(prefs[0]) + ' · ' + prefs[0].title : '等我们慢慢了解彼此。', knowledge)}
  </div>`;
}
