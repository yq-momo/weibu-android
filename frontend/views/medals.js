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
      <svg viewBox="0 0 42 17" width="39" height="16" fill="none" stroke="currentColor"
        stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
        <path d="M8 4C-10 15 44 16 35 5M31 3L38 5 35 10"/>
      </svg>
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
  const date = `<time datetime="${esc(x.date)}">${esc(when)}</time>`;
  const source = businessSnapshot.growth[x.date]?.a ?
    `<button class="award-turnback" data-award-day="${esc(x.date)}" aria-label="翻看${esc(when)}的一日笺">
      ${icon('book',17)}${date}</button>` : date;
  return `<div class="open-piece" data-memento="${esc(x.id)}">
    <div class="engraving">${medalRosette()}${medalTurn(x)}</div>
    <div class="inscription">
      <h3>${esc(x.name)}</h3>
      <p class="collection-fact" aria-live="polite">${esc(awardCaption(x))}</p>
      ${source}
    </div>
  </div>`;
}

// The date belongs to the award. Its letter changes with corrected evidence.
// Leave no empty slots inviting someone to complete a set.
function keepsake(x,active) {
  return `<button class="collection-item" data-piece="${esc(x.id)}"
      aria-pressed="${active}" aria-label="${esc(x.name)}，${esc(x.date)}">
      ${growthMedal(x.kind,x.level)}
    </button>`;
}

let currentPiece = '';
function bindKeepsakes() {
  const chapter = $('.anthology');
  if (!chapter || !$('.open-piece')) return;
  const awards = growthAwards();
  const rail = chapter.querySelector('.collection-rail');
  const buttons = [...chapter.querySelectorAll('[data-piece]')];
  function present() {
    const face = chapter.querySelector('.open-piece');
    const x = awards.find(item=>item.id===face.dataset.memento);
    const medal = face.querySelector('.turn-medal');
    function turn() {
      const reverse = medal.getAttribute('aria-pressed') !== 'true';
      medal.setAttribute('aria-pressed',String(reverse));
      medal.setAttribute('aria-label',reverse ? '翻回'+x.name+'的正面' : '翻看'+x.name+'的获得依据');
      face.querySelector('.collection-fact').textContent = reverse ? x.evidence : awardCaption(x);
    }
    medal.onclick = turn;
    bindPageTurn(medal,turn);
    const link = face.querySelector('[data-award-day]');
    if (link) {
      link.disabled = selection;
      link.onclick = () => { if (!selection) showLetter(link.dataset.awardDay); };
    }
  }
  present();
  if (!rail) return;
  function choose(i) {
    const button=buttons[i];
    if (!button) return;
    if (button.getAttribute('aria-pressed') === 'true') return chapter.querySelector('.turn-medal').click();
    currentPiece = button.dataset.piece;
    buttons.forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
    const x = awards.find(item=>item.id===currentPiece);
    chapter.querySelector('.open-piece').outerHTML = frontispiece(x);
    present();
    const rect = button.getBoundingClientRect(), frame = rail.getBoundingClientRect();
    const effect = reducedMotion() ? 'auto' : 'smooth';
    if (rect.left<frame.left+10 || rect.right>frame.right-10)
      rail.scrollBy({left:rect.left-frame.left+rect.width/2-frame.width/2,behavior:effect});
    const cover = chapter.querySelector('.open-piece');
    const top = cover.getBoundingClientRect().top-$('main').getBoundingClientRect().top;
    if (top<0) $('main').scrollBy({top:top-12,behavior:effect});
    if (cover.animate && !reducedMotion()) cover.animate([
      {opacity:.55, transform:'translateY(6px)'},{opacity:1,transform:'none'}],
      {duration:260,easing:'ease-out'});
  }
  buttons.forEach((b,i) => {
    b.onclick = () => choose(i);
    b.onkeydown = e => {
      if (e.key!=='ArrowLeft' && e.key!=='ArrowRight') return;
      e.preventDefault();
      const next = i+(e.key==='ArrowRight'?1:-1);
      if (!buttons[next]) return;
      buttons[next].focus({preventScroll:true});
      choose(next);
    };
  });
}
