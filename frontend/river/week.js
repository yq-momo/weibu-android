// A day owns a narrow column of water, but only its tab is a control.
// The surface above it can move independently without changing the date.
function riverDay(facts,index) {
  const seed = riverSeed(facts.date);
  const n = Math.min(8,facts.a || 0);
  const lanes = [3,1,6,4,0,7,2,5];
  const wakes = [];
  const vessels = Array.from({length:n},(_,j) => {
    const id = facts.completed?.[j]?.id || facts.date+'-'+j;
    const lane = seed%2 ? lanes[j] : 7-lanes[j];
    const phase = (seed >>> (j+1))%11;
    const x = (lane%2 ? 42 : 58)+phase-5;
    const y = 6+lane*12.2+(n<4 ? ((seed>>>2)%7-3)*1.3 : 0);
    wakes.push({x,y});
    return `<span data-action-leaf="${j}">${paperBoat(id,x,y,42+y*.26,index*41+j*43)}</span>`;
  }).join('');
  const glint = wakes.sort((a,b)=>b.y-a.y).map(p=>`L${p.x} ${p.y}`).join(' ');
  const guide = glint ? `<svg class="water-thread" viewBox="0 0 100 100" preserveAspectRatio="none"
    aria-hidden="true"><path d="M50 110 ${glint}" vector-effect="non-scaling-stroke"/></svg>` : '';
  const active = growthSelected === facts.date;
  const stamp = facts.goal ? ' met' : '';
  const offset = facts.offset;
  const info = facts.unverified ? '记录暂不可核实' : facts.a == null ? '无记录' :
    `完成 ${facts.a} 个行动单元${facts.goal ? '，达到基本目标' : ''}`;
  const action = selection ? '选择引用' : '打开一日笺';
  return `<button class="river-day${active ? ' active' : ''}${stamp}" data-grow-day="${index}"
      aria-pressed="${active}" aria-label="${dateLabel(offset)}，${info}，${action}">
    <span class="berths" aria-hidden="true">${guide}${vessels}</span>
    <span class="river-date"><small>${offset ? weekdayName(offset) : '今'}</small>${date(offset).getDate()}</span>
  </button>`;
}

function memorySubjects(facts) {
  const list = (facts.completed || []).map(unit => unit.actions.map(a =>
    `<span class="memory-entry" ${ref(a.id,a.title,'action',facts.offset)}>${esc(a.title)}</span>`).join('')).join('');
  const label = dateLabel(facts.offset);
  return `<div class="memory-date" ${ref('day:'+facts.date,label+' · 当日记录','date',facts.offset)}>
    <b>${label}</b><span>整天的记录</span></div>${list}`;
}
function garden(days) {
  const end = growthReach;
  const start = end-6, when = weekLabel(end);
  const earlier = end > firstReach(), later = end < 0;
  const selectedDate = days.find(d => d.date === growthSelected);
  const enter = growthEnter;
  growthEnter = false;
  const suffix = later ? '，历史七天' : '，最近七天';
  const range = ref('period:'+dateKey(start)+':'+dateKey(end),when,'period');
  return `<section class="garden growth-garden${enter ? ' grow-enter' : ''}" aria-label="${when}${suffix}">
    <div class="river-scene">
      <div class="river-dates${selectedDate ? ' tracing' : ''}" role="group" aria-label="${when}，轻点日期回看，左右滑动翻周">
        ${days.map(riverDay).join('')}
      </div>
    </div>
    <div class="garden-range">
      <button aria-label="前七天" data-reach="${end-7}"${earlier ? '' : ' disabled'}>${icon('left',17)}</button>
      <div class="garden-title" ${range} data-ref-start="${dateKey(start)}" data-ref-end="${dateKey(end)}">
        <time>${when}</time>
      </div>
      <button aria-label="后七天" data-reach="${end+7}"${later ? '' : ' disabled'}>${icon('right',17)}</button>
      ${later && end<-7 ? '<button class="back-to-water" data-reach="0">回今天</button>' : ''}
    </div>
    ${!days.some(d=>d.a) ? `<p class="garden-note">${days.some(d=>d.unverified) ? '部分记录暂时无法核实。' :
      later ? '这一周没有留下小船。' : '每完成一个行动单元，就有一叶纸船入水。'}</p>` : ''}
    <section id="daydetail" class="growth-detail" aria-label="选择这一天或其中的行动" hidden></section>
  </section>`;
}

// Changing a date highlights its boats. Only a voluntary tap opens the
// letter. When quoting, the same tap exposes the day's selectable objects.
function syncMemoryPicker() {
  const block = $('#daydetail');
  if (!block) return;
  if (!selection) {
    block.hidden = true;
    block.textContent = '';
    delete block.dataset.date;
  } else {
    const days = growthData(growthReach);
    const subject = days.find(d=>d.date===growthSelected) || days[6];
    if (block.dataset.date !== subject.date) {
      block.dataset.date = subject.date;
      block.innerHTML = memorySubjects(subject);
      block.hidden = false;
    }
  }
  for (const button of document.querySelectorAll('[data-grow-day]')) {
    const label = button.getAttribute('aria-label');
    button.setAttribute('aria-label',label.replace(/(选择引用|打开一日笺)$/,selection ? '选择引用' : '打开一日笺'));
  }
}
function selectGrowthDay(index) {
  const facts = growthData(growthReach)[index];
  if (!facts) return;
  growthSelected = facts.date;
  for (const el of document.querySelectorAll('[data-grow-day]')) {
    const active = +el.dataset.growDay === index;
    el.classList.toggle('active',active);
    el.setAttribute('aria-pressed', String(active));
  }
  $('.river-dates').classList.add('tracing');
  $('.revisit-point').innerHTML = lastStep(reviewStartingPoint());
  if (selection) updateSelection();
  else showLetter(facts.date);
}

let turnRequest = 0;
function mountReach() {
  const stage = $('.garden .river-scene');
  if (!stage) return;
  const distance = Math.sin(-growthReach/7*.85);
  mountRiver(stage,distance);
  bindWater(stage);
}
async function turnReach(end, keyboard = false, renew = false) {
  const gardenNow = $('.garden');
  if (!gardenNow || gardenNow.hasAttribute('aria-busy') || activeDialog || !validReach(end) || (!renew && end===growthReach)) return;
  const request = ++turnRequest;
  gardenNow.setAttribute('aria-busy','true');
  const loaded = await readWeek(end);
  if (request !== turnRequest) return;
  gardenNow.removeAttribute('aria-busy');
  if (!loaded || !gardenNow.isConnected || activeDialog || page !== 'growth') return;
  const previous = growthReach, direction = Math.sign(end-previous);
  const oldPrint = gardenNow.querySelector('.river-print');
  growthReach = end;
  if (previous !== end) growthSelected = null;
  gardenNow.outerHTML = garden(growthData(end));
  mountReach();
  bindMemories();
  $('.revisit-point').innerHTML = lastStep(reviewStartingPoint());
  updateSelection();
  const fresh = $('.garden .river-scene');
  if (keyboard) fresh.querySelector('[data-grow-day="6"]').focus({preventScroll:true});
  if (!direction || !fresh.animate || reducedMotion()) return;
  const easing='cubic-bezier(.18,.78,.21,1)';
  if (oldPrint) {
    // Fade only the old scenery. No outgoing controls or duplicate IDs.
    oldPrint.className = 'earlier-bank';
    fresh.insertBefore(oldPrint,$('.river-dates'));
    const fade = oldPrint.animate([{opacity:1},{opacity:0,transform:`translateX(${-direction*32}px)`}],
      {duration:370,easing});
    fade.onfinish = fade.oncancel = () => oldPrint.remove();
  }
  const tabs = fresh.querySelector('.river-dates');
  tabs.animate([{transform:`translateX(${direction*52}px)`,opacity:.18},{transform:'none',opacity:1}],
    {duration:340,easing});
}
function bindMemories() {
  const area = $('.river-dates');
  if (!area) return;
  const stage = area.closest('.river-scene');
  bindPageTurn(area,(step,keyboard)=>turnReach(growthReach+step*7,keyboard),dx => {
    const distance = inkClamp(dx*.068,-11,11);
    stage.style.setProperty('--shift',distance+'px');
    stage.style.setProperty('--breathe',1+Math.abs(distance)*2.05/stage.clientWidth);
    stage.classList.toggle('floating-bank',Boolean(dx));
  });
  for (const button of area.querySelectorAll('[data-grow-day]')) {
    button.onclick = () => {
      // Choosing a day takes precedence even if its letter closes before
      // the previous, slower history request returns.
      ++turnRequest;
      stage.closest('.garden').removeAttribute('aria-busy');
      selectGrowthDay(+button.dataset.growDay);
    };
    button.onkeydown = e => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault();
      const step = e.key === 'ArrowLeft' ? -1 : 1;
      const neighbor = area.querySelector('[data-grow-day="'+(+button.dataset.growDay+step)+'"]');
      if (neighbor) neighbor.focus();
      else turnReach(growthReach+step*7,true);
    };
  }
  for (const arrow of document.querySelectorAll('[data-reach]'))
    arrow.onclick = e => turnReach(+arrow.dataset.reach,!e.detail);
  if (!haveWeek(growthReach)) turnReach(growthReach,false,true);
}
