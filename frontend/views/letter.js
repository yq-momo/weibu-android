// A day is a view onto live receipts, never a separate award or a saved
// snapshot. The same page can be opened here or from any of the seven dates.
function letterEntries(facts) {
  return [...(facts.completed || [])].sort((a,b) =>
    (a.markedAt || '99').localeCompare(b.markedAt || '99'));
}
function letterButton(index, reached = false) {
  const day = growthData()[index];
  if (!day?.a) return '';
  const label = index === 6 ? '今日小笺' : '一日笺';
  return `<button class="letter-link${reached ? ' goal-letter' : ''}" data-letter="${index}"${selection ? ' disabled' : ''}>
      <span class="letter-mini"><canvas aria-hidden="true" width="320" height="182"></canvas></span>
      ${reached ? `<span class="letter-invite">今天，走到这里就很好。<small>${label}${icon('arrow',15)}</small></span>` :
        `<span>${label}</span>${icon('arrow',16)}`}
    </button>`;
}
function bindLetterLink() {
  const link = $('[data-letter]');
  if (!link) return;
  const day = growthData()[+link.dataset.letter];
  const entries = letterEntries(day);
  const marked = entries.filter(u => u.markedAt).pop();
  link.onclick = () => { if (!selection && !activeDialog) showLetter(day.date); };
  requestAnimationFrame(() => {
    if (link.isConnected) drawDay(link.querySelector('canvas'), day.date, marked?.markedAt);
  });
}

function reviewDate(iso) {
  const day = growthData().findIndex(d => d.date === iso);
  if (selection || day < 0) return;
  const label = dateLabel(day - 6);
  growthChat([{type:'date',id:'day:'+iso,date:iso,revision:businessSnapshot.revision,label:label+' · 当日记录'}],
    '我想回看' + label + '这一天。', {type:'review',kind:'period',suggestedRange:{startDate:iso,endDate:iso}});
}

function letterRows(entries) {
  return entries.map((u,i) => {
    const name = u.actions.map(a => esc(a.title)).join('、') || '已完成的行动单元';
    return `<button data-instant="${i}" aria-pressed="false"${!u.markedAt ? ' disabled' : ''}>
      <time>${u.markedAt || '已记下'}</time><span>${name}</span></button>`;
  }).join('');
}

// Keep the shore in place as the light changes. Only the pixels from the
// preceding moment fade out. Boats, hit targets and focus stay live.
function lightPrint(plate, iso, time) {
  const canvas = plate.querySelector('canvas');
  const height = Math.max(456,Math.min(1360,Math.round(800*plate.clientHeight/(plate.clientWidth || 800))));
  if (canvas.dataset.light === time && height === canvas.height) return canvas;
  plate.querySelector('.previous-light')?.remove();
  if (height === canvas.height && canvas.hasAttribute('data-light') && canvas.animate && !reducedMotion()) {
    const old = document.createElement('canvas');
    old.className = 'previous-light';
    old.setAttribute('aria-hidden','true');
    old.width = canvas.width;
    old.height = canvas.height;
    old.getContext('2d')?.drawImage(canvas,0,0);
    canvas.after(old);
    const fade = old.animate([{opacity:1},{opacity:0}],{duration:460,easing:'ease-in-out'});
    fade.onfinish = fade.oncancel = () => old.remove();
  }
  drawDay(canvas,iso,time,height);
  canvas.dataset.light = time;
  return canvas;
}

const letterObserver = new ResizeObserver(([{target}]) => {
  if (!target.isConnected) return;
  lightPrint(target,target.closest('.letter-front').dataset.date,target.querySelector('canvas').dataset.light || '');
});

// Positions follow the order of known minutes. This is a detented reader,
// not a proportional chart of time spent, work or value.
function minuteRibbon(moments) {
  if (moments.length < 2) return '';
  const end = moments.length-1;
  const ticks = end > 13 ? '' : moments.map((_,i) => `<i style="left:${i*100/end}%"></i>`).join('');
  return `<div class="minute-ribbon">
      <time class="print-time" aria-hidden="true"></time>
      <div class="minute-track"><div aria-hidden="true">${ticks}</div>
        <input type="range" aria-label="按勾选时间回看" min="0" max="${end}" step="1" value="${end}">
      </div>
      <span class="minute-hint" aria-hidden="true">轻划画面</span>
    </div>`;
}

// Keep the other seven berths fixed on a very full day. The final berth
// follows the selected action so a late entry can always be found.
function letterBoats(entries, pick) {
  const moorings = [[42,78,12],[64,71,8.6],[72,87,12],[25,70,9],[29,88,11],[56,85,12],[53,67,7.2],[81,74,8]];
  const boats = entries.slice(0,8);
  if (pick && entries.indexOf(pick) >= 8) boats[7] = pick;
  return boats.map((u,i) => paperBoat(u.id,...moorings[i])).join('');
}

function letterHeading(label, iso, index) {
  return `<span class="print-name">${label}</span>
    <time class="letter-date" datetime="${iso}">${dateLabel(index-6)}<small>${iso.slice(0,4)} 年<br>星期${weekdayName(index-6)}</small></time>`;
}

function showLetter(iso, keepId = '') {
  if (selection || (activeDialog && activeDialog !== 'letter')) return;
  const days = growthData();
  const index = days.findIndex(d => d.date === iso);
  if (index < 0) {
    if (activeDialog === 'letter') closeSheet();
    return;
  }
  const facts = days[index];
  const entries = letterEntries(facts);
  const times = entries.filter(u => u.markedAt);
  // Equal minutes share one moment. Without a timestamp for every unit
  // there is no reliable order, so retain the whole scene at every touch.
  const moments = [...new Map(times.map(u => [u.markedAt,u])).values()];
  const timeline = moments.length > 1 && times.length === facts.a;
  const hint = timeline ? '' : times.length > 1 ? '点行动找小船' : times.length ? '画中天色取自勾选时间' : '';
  const label = index === 6 ? '今日小笺' : '一日笺';
  const status = facts.a == null ? '暂无行动记录' :
    !facts.a ? '这一天还没有完成的行动单元' : `完成 ${facts.a} 个行动单元`;
  if (activeDialog !== 'letter') {
    openSheet(label,
      `<div class="letter-front"></div><div class="letter-foot">
        <button data-flip="-1" aria-label="前一天">${icon('left',22)}</button>
        <button class="memory-talk" id="askDay">${icon('ai',18)}回看这一天</button>
        <button data-flip="1" aria-label="后一天">${icon('right',22)}</button>
      </div>`, 'letter');
  }
  $('#sheet-title').innerHTML = letterHeading(label, iso, index);
  const sheet = $('.letter-front');
  letterObserver.disconnect();
  sheet.dataset.date = iso;
  sheet.innerHTML = `<div class="letter-page">
    <div class="print-plate river-scene">
      <canvas role="img" width="800" height="456"></canvas>
      <div class="print-boats">${letterBoats(entries)}</div>
    </div>
    ${timeline ? minuteRibbon(moments) : ''}
    <div class="letter-summary">
      <p class="letter-facts">${facts.a ? '当天' : ''}${status}${hint ? `<span>${hint}</span>` : ''}</p>
      ${facts.goal ? targetSeal() : ''}
    </div>
    ${entries.length > 8 ? '<p class="letter-limit">水面上最多有 8 叶船，轻点记录可以找到对应的船。</p>' : ''}
    <div class="letter-log">${letterRows(entries)}</div>
  </div>`;
  const plate = sheet.querySelector('.print-plate');
  const reader = sheet.querySelector('.minute-track input');
  function light(up) {
    const mark = up?.markedAt || '';
    if (up?.id === sheet.dataset.active && sheet.dataset.ready) return;
    sheet.dataset.active = up?.id || '';
    sheet.dataset.ready = '1';
    const canvas = lightPrint(plate,iso,mark);
    const earlier = timeline && mark !== moments[moments.length-1].markedAt;
    if (entries.length > 8) plate.querySelector('.print-boats').innerHTML = letterBoats(entries,up);
    const visible = earlier ? times.filter(u => u.markedAt <= mark).length : entries.length;
    if (reader) {
      const cursor = moments.findIndex(m => m.markedAt === mark);
      reader.value = cursor;
      reader.setAttribute('aria-valuetext', `${mark}，当时已完成 ${visible} 个行动单元`);
      sheet.querySelector('.print-time').textContent = mark;
      sheet.querySelector('.minute-track').style.setProperty('--passed', cursor * 100 / (moments.length-1) + '%');
    }
    canvas.setAttribute('aria-label', dateLabel(index-6) + (mark ? '，按 ' + mark + ' 勾选时刻着色' : '') +
      '的江岸版画' + (earlier ? '，当时已完成 ' + visible + ' 个行动单元' : ''));
    sheet.querySelectorAll('[data-instant]').forEach(row =>
      row.setAttribute('aria-pressed',String(entries[+row.dataset.instant] === up)));
    plate.querySelectorAll('[data-boat]').forEach((boat,i) => {
      const active = boat.dataset.boat === up?.id;
      boat.classList.toggle('later', i >= visible);
      boat.classList.toggle('lit',active);
      if (active && !reducedMotion()) {
        const rect = boat.getBoundingClientRect();
        ripple(plate,rect.x+rect.width*.5,rect.y+rect.height*.72);
      }
    });
  }
  sheet.removeAttribute('data-ready');
  light(times.find(u => u.id===keepId) || times[times.length-1]);
  letterObserver.observe(plate);
  sheet.querySelectorAll('[data-instant]').forEach(b => b.onclick = () => {
    light(entries[+b.dataset.instant]);
    const y = plate.getBoundingClientRect().top;
    if (y < sheet.getBoundingClientRect().top - plate.clientHeight*.4)
      sheet.scrollTo({top:0,behavior:reducedMotion() ? 'auto' : 'smooth'});
  });
  bindWater(plate);
  if (timeline) {
    reader.oninput = () => light(moments[+reader.value]);
    bindScrub(plate,moments.length,i => light(moments[i]));
  }
  $('#askDay').onclick = () => reviewDate(iso);
  document.querySelectorAll('[data-flip]').forEach(b => {
    const step = +b.dataset.flip;
    b.disabled = !days[index+step];
    const other = days[index+step];
    const arrow = icon(step < 0 ? 'left' : 'right',17);
    b.innerHTML = `${step < 0 ? arrow : ''}<span>${other ? date(index+step-6).getDate()+'日' : ''}</span>${step > 0 ? arrow : ''}`;
    b.setAttribute('aria-label', (step < 0 ? '前一天' : '后一天') + (other ? '，'+dateLabel(index+step-6) : ''));
    b.onclick = () => {
      const next = days[index+step];
      if (!next) return;
      showLetter(next.date);
      sheet.scrollTop = 0;
      if (!reducedMotion() && sheet.animate)
        sheet.animate([{opacity:.56,transform:`translateX(${step*16}px)`},{opacity:1,transform:'none'}],
          {duration:265,easing:'cubic-bezier(.18,.8,.25,1)'});
      if (b.disabled) $('[data-flip]:enabled')?.focus({preventScroll:true});
    };
  });
}
