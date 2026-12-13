// Each slot in the artwork refers to a particular existing achievement level.
// Slot zero is the neutral sprout before the first award, never an extra award.
const medalSlots = {
  bloom: [1, 2, 3, 4, 5],
  action: [6, 7, 8, 9, 10],
  baseline: [12, 13, 14, 15],
  restart: [11, 16, 17],
};

function growthMedal(kind, level = 1) {
  const slot = medalSlots[kind]?.[level - 1] ?? 0;
  // Background positions center the printed discs in the 6 × 3 sprite.
  const x = [0.6, 20.3, 40.1, 59.9, 79.7, 99.35][slot % 6];
  const y = [2.45, 50.55, 98.85][Math.floor(slot / 6)];
  return `<span class="growth-medal-art" aria-hidden="true" style="background-position:${x}% ${y}%"></span>`;
}

// The same object can be turned over both on the open page and in the
// collection. Its reverse is the actual award date, not the viewing date.
function medalTurn(x) {
  const [year, month, day] = x.date.split('-');
  const label = esc(year)+'年'+Number(month)+'月'+Number(day)+'日';
  return `<button class="turn-medal" aria-pressed="false" aria-label="翻看${esc(x.name)}的背面，刻着${label}">
    <span class="coin" aria-hidden="true">
      <span class="face">${growthMedal(x.kind,x.level)}</span>
      <span class="face reverse">
        ${icon('today',26)}<b>${esc(month)}·${esc(day)}</b><small>${esc(year)}</small>
      </span>
    </span>
    <span class="turn-caption" aria-hidden="true">
      <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M5 8c2-5 12-5 14 0m0 8c-2 5-12 5-14 0M3 10c-4 6 22 6 18 0M9 11l-3 2.6L8 17"/></svg>翻面
    </span>
  </button>`;
}

// Small engraved lines, like the wakes on the water above. A single rosette,
// drawn here rather than making a second version of each medal illustration.
function medalRosette() {
  return `<svg class="rosette" viewBox="-80 -80 160 160" aria-hidden="true">
    <circle r="66"/><circle r="75"/>
    ${Array.from({length:18},(_,i) => `<ellipse transform="rotate(${i*10})" rx="74" ry="57"/>`).join('')}
  </svg>`;
}

function awardCaption(x) {
  // Read the recorded threshold, never today's count. The collection
  // preserves the service's full wording, including recovery criteria.
  const level = achievementSeries.find(s => s.id === x.kind)?.levels[x.level - 1];
  if (!level) return x.evidence;
  const n = level[0];
  if (x.kind === 'action') return n === 1 ? '你在这里留下了第一步。' : `已有 ${n} 个日子，留下了你行动的足迹。`;
  if (x.kind === 'baseline') return `有 ${n} 天，你完成了当日的基本目标。`;
  if (x.kind === 'restart') return n === 1 ? '停了一段时间，你又迈出了一步。' : `重新出发后，你又有了 ${n} 个行动日。`;
  if (x.kind === 'bloom') return level[2] === 'streak' ? '那一周，每天的安排都恰好做完了。' :
    (n === 1 ? '这一天，计划里的事都做完了。' : `有 ${n} 天，计划里的事都做完了。`);
  return x.evidence;
}

function frontispiece(x) {
  if (!x) return `<div class="first-piece">
    ${growthMedal('default')}<p>第一次行动、再一次出发，都会有自己的纪念。</p></div>`;
  const [year,month,day] = x.date.split('-');
  const when = (year === dateKey(0).slice(0,4) ? '' : year+'年')+Number(month)+'月'+Number(day)+'日';
  const withinWeek = growthData().some(d => d.date === x.date && d.a);
  const link = withinWeek ? `<button class="award-turnback" data-award-day="${esc(x.date)}">
    翻看当天小笺 ${icon('arrow',15)}</button>` : '';
  return `<div class="open-piece">
    <div class="engraving">${medalRosette()}${medalTurn(x)}</div>
    <div class="inscription">
      <time datetime="${esc(x.date)}">${esc(when)}获得</time>
      <h3>${esc(x.name)}</h3>
      <p>${esc(awardCaption(x))}</p>
      ${link}
    </div>
  </div>`;
}

// The reverse carries the day the service awarded the piece. No new levels
// or guessed dates. Its original day is available while it is in the week.
function keepsake(x) {
  const name = esc(x.name);
  const art = growthMedal(x.kind,x.level);
  const [year,month,day] = x.date.split('-');
  const date = esc(year)+'年'+Number(month)+'月'+Number(day)+'日';
  const withinWeek = growthData().some(item => item.date === x.date && item.a);
  const link = withinWeek
    ? `<button data-award-day="${esc(x.date)}">翻看这一天的小笺 ${icon('arrow',15)}</button>` : '';
  return `<details class="collection-item" data-memento="${esc(x.id)}">
    <summary aria-label="${name}，查看获得依据">${art}<span>${name}</span>${icon('up',17)}</summary>
    <div class="collection-fact">
      ${medalTurn(x)}
      <time datetime="${esc(x.date)}">${date}获得</time>
      <p>${esc(x.evidence)}</p>${link}
    </div>
  </details>`;
}

function bindKeepsakes() {
  document.querySelectorAll('.turn-medal').forEach(turn => {
    turn.onclick = () => {
      turn.setAttribute('aria-pressed',String(turn.getAttribute('aria-pressed') !== 'true'));
    };
  });
  document.querySelectorAll('[data-award-day]').forEach(link => {
    link.onclick = () => { if (!selection) showLetter(link.dataset.awardDay); };
  });
  const pieces = document.querySelectorAll('.collection-item');
  pieces.forEach(piece => {
    const turn = piece.querySelector('.turn-medal');
    piece.ontoggle = () => {
      if (!piece.open) {
        turn.setAttribute('aria-pressed','false');
        return;
      }
      if (!piece.isConnected) return;
      pieces.forEach(other => { if (piece !== other) other.open = false; });
      const main = $('main');
      const frame = main.getBoundingClientRect();
      const box = piece.getBoundingClientRect();
      const delta = Math.min(box.top-frame.top-12, Math.max(0,box.bottom-frame.bottom+12));
      if (!activeDialog && delta)
        main.scrollBy({top:delta,behavior:reducedMotion() ? 'auto' : 'smooth'});
    };
  });
}
