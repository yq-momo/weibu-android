const navPages = ['today', 'plan', 'growth'];
function syncNav(target) {
  const nav = $('#nav');
  if (!nav.querySelector('[data-nav]')) {
    nav.innerHTML =
      [
        ['today', '今日'],
        ['plan', '规划'],
        ['growth', '生长'],
      ]
        .map(
          ([id, title]) =>
            `<button data-nav="${id}"><span class="glyph">${icon(id)}</span><span>${title}</span></button>`,
        )
        .join('');
  }
  nav.querySelectorAll('[data-nav]').forEach((b) => {
    let on = b.dataset.nav === target;
    b.classList.toggle('active', on);
    b.setAttribute('aria-current', on ? 'page' : 'false');
  });
}

const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const planViews = ['day', 'matrix', 'pool'];
let activeMotion = null;

let bankTurn = null;
function finishMotion(cancelTurn = true) {
  activeMotion?.cancel();
  activeMotion = null;
  if (cancelTurn && bankTurn && !bankTurn.rendering) {
    const turn = bankTurn;
    bankTurn = null;
    delete document.documentElement.dataset.turn;
    delete document.documentElement.dataset.arrived;
    turn.animation?.skipTransition();
  }
}

// Only the scrollable surface turns. Keep the three destinations, the
// envelope and the active selection in the same physical place throughout.
function turnBank(target,direction,show) {
  const root = document.documentElement;
  const turn = {target,rendering:false};
  const finish = () => {
    if (bankTurn !== turn) return;
    bankTurn = null;
    delete root.dataset.turn;
    delete root.dataset.arrived;
  };
  bankTurn = turn;
  root.dataset.turn = direction > 0 ? 'forward' : 'back';
  try {
    turn.animation = document.startViewTransition(() => {
      // skipTransition() does not cancel the update callback. A newer tap,
      // an open sheet or a new gesture always wins over an older request.
      if (bankTurn !== turn || activeDialog) return;
      turn.rendering = true;
      try {
        // Capture the outgoing page alone. Snapshotting the incoming one
        // hides its real hit targets until the end of the animation.
        root.dataset.arrived = '';
        show();
        $('main').scrollTop = 0;
        syncPinned();
      } finally {
        turn.rendering = false;
      }
    });
    turn.animation.ready.catch(() => {});
    turn.animation.finished.then(finish,error => { finish(); throw error; });
  } catch {
    finish();
    animateSwap('#page',direction,show,true);
  }
}
function settleBank() {
  if (bankTurn && bankTurn.target === page) finishMotion();
}
document.addEventListener('pointerdown',settleBank,true);
document.addEventListener('keydown',settleBank,true);
document.addEventListener('wheel',settleBank,{passive:true});
matchMedia('(prefers-reduced-motion: reduce)').addListener(e => {
  if (e.matches) finishMotion(bankTurn?.target === page);
});

// Older WebViews use a shorter composited slide with no duplicate content.
function animateSwap(selector, direction, mutate, resetScroll = false) {
  finishMotion();
  mutate();
  if (resetScroll) $('main').scrollTop = 0;
  syncPinned();
  const next = $(selector);
  if (!next?.animate || reducedMotion()) return;
  const full = selector === '#page', day = selector === '.plan-day-body';
  const distance = full ? Math.min(64,next.clientWidth*.16) : day ? 18 : 29;
  const animation = next.animate([
    { transform:'translateX('+direction*distance+'px)', opacity:full ? .62 : .78 },
    { transform:'translateX(0)', opacity:1 },
  ], { duration:full ? 264 : day ? 176 : 213, easing:'cubic-bezier(.18,.8,.25,1)' });
  activeMotion = animation;
  animation.onfinish = () => { if (activeMotion === animation) activeMotion = null; };
}

function switchPage(target) {
  if (bankTurn?.target === target) return;
  finishMotion();
  if (trailState) closeTrail();
  if (target === page) return;
  const dir = navPages.indexOf(target) > navPages.indexOf(page) ? 1 : -1;
  const show = () => {
    page = target;
    if (target === 'growth') {
      growthEnter = true;
      growthReach = 0;
      currentPiece = '';
      growthOpen.clear();
      growthSelected = null;
    }
    render();
  };
  if (document.startViewTransition && !reducedMotion() && !selection && !document.hidden)
    turnBank(target,dir,show);
  else animateSwap('#page',dir,show,true);
}
function render(keep = '') {
  releaseOrder();
  finishMotion(bankTurn?.target === page);
  const root = $('#page');
  const onToday = Boolean(businessSnapshot) && page === 'today';
  root.classList.toggle('day-view', onToday);
  root.classList.toggle('quiet-day', onToday && !tasks().length);
  if (!businessSnapshot) {
    root.innerHTML = `<div class="data-state">${businessError ? esc(businessError) + '<button class="text-button" id="retryData">重试</button>' : `<div class="data-loading" role="status" aria-label="正在读取本地数据">${icon('crossing', 58)}</div>`}</div>`;
    syncNav(page);
    updateSelection();
    bindPage();
    if ($('#retryData')) $('#retryData').onclick = () => refreshBusiness();
    return;
  }
  const rail = keep ? root.querySelector('.plan-page .switcher') : null;
  if (page === 'plan' && rail) {
    const template = document.createElement('template');
    template.innerHTML = plan();
    const fresh = template.content;
    const currentBody = root.querySelector('.plan-day-body'),
      newBody = fresh.querySelector('.plan-day-body');
    if (keep === 'date' && currentBody && newBody) {
      currentBody.replaceWith(newBody);
      root.querySelector('.week-head').replaceWith(fresh.querySelector('.week-head'));
      root.querySelectorAll('[data-day]').forEach((b) => {
        const on = +b.dataset.day === planDay;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', String(on));
      });
    } else {
      root.querySelector('.plan-content').replaceWith(fresh.querySelector('.plan-content'));
    }
    rail.querySelectorAll('[data-view]').forEach((b) => {
      const on = b.dataset.view === planView;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', String(on));
    });
  } else {
    root.innerHTML = page === 'today' ? today() : page === 'plan' ? plan() : growth();
  }
  syncNav(page);
  if (typeof syncAppPage === 'function') syncAppPage();
  if (trailState) showTrail();
  observeToday();
  syncPinned();
  updateSelection();
  bindPage();

  syncAchievementFeedback();
}
function switchPlanView(target) {
  if (page !== 'plan') return;
  if (target === planView) return;
  const dir = planViews.indexOf(target) > planViews.indexOf(planView) ? 1 : -1;
  animateSwap(
    '.plan-content',
    dir,
    () => {
      planView = target;
      render('view');
    },
    true,
  );
}
function switchPlanDay(target) {
  if (page !== 'plan' || planView !== 'day') return;
  if (target === planDay) return;
  const dir = target > planDay ? 1 : -1;
  animateSwap('.plan-day-body', dir, () => {
    planDay = target;
    render('date');
  });
}
// Both calendars let a horizontal pull turn one page. Vertical movement,
// a second pointer and a short pull must leave the user's date intact.
function bindPageTurn(area,onTurn,pan) {
  if (!area || area.dataset.turnBound) return;
  area.dataset.turnBound = 'true';
  let drag = null, consumed = false;
  const reset = () => {
    if (!drag) return;
    const moved = drag.dx;
    drag = null;
    area.style.removeProperty('transform');
    if (moved) pan?.(0);
    if (moved && !reducedMotion() && area.animate)
      area.animate([{transform:`translateX(${moved*.32}px)`},{transform:'none'}],{duration:155});
  };
  area.addEventListener('pointerdown',e => {
    if (!e.isPrimary || e.button !== 0 || activeDialog) return reset();
    drag = {x:e.clientX,y:e.clientY,id:e.pointerId,dx:0};
    consumed = false;
  });
  area.addEventListener('pointermove',e => {
    if (!e.buttons || e.pointerId !== drag?.id) return;
    const dx = e.clientX-drag.x, dy = e.clientY-drag.y;
    if (!consumed) {
      if (Math.abs(dy)>Math.abs(dx) && Math.abs(dy)>7) return reset();
      if (Math.abs(dx)<9 || Math.abs(dx)<Math.abs(dy)*1.3) return;
      area.setPointerCapture(e.pointerId);
      consumed = true;
    }
    drag.dx = dx;
    if (!reducedMotion()) {
      area.style.transform = `translateX(${dx*.32}px)`;
      pan?.(dx);
    }
  });
  area.addEventListener('touchmove',e => {
    if (drag && consumed && e.touches.length === 1 && e.cancelable) e.preventDefault();
  },{passive:false});
  area.addEventListener('pointercancel',reset);
  area.addEventListener('lostpointercapture',e => {
    if (e.target === area && e.pointerId === drag?.id) reset();
  });
  area.addEventListener('pointerup',e => {
    if (e.pointerId !== drag?.id) return;
    const dx = e.clientX-drag.x;
    if (!consumed || Math.abs(dx)<Math.min(54,area.clientWidth*.15)) return reset();
    drag = null;
    area.style.removeProperty('transform');
    pan?.(0);
    onTurn(dx<0 ? 1 : -1);
  });
  area.addEventListener('click',e => {
    if (consumed && e.detail) {
      e.stopImmediatePropagation();
      e.preventDefault();
    }
  },true);
  area.addEventListener('keydown',e => {
    if (!['PageUp','PageDown'].includes(e.key)) return;
    e.preventDefault();
    onTurn(e.key === 'PageUp' ? -1 : 1,true);
  });
}

function bindCalendar() {
  const strip = $('.dates');
  if (!strip) return;
  bindPageTurn(strip,(delta,keyboard) => {
    switchPlanWeek(delta);
    if (keyboard) $('.dates .active')?.focus({preventScroll:true});
  });
  const input = $('#plan-date');
  input.onchange = () => {
    if (!input.value || !input.checkValidity() || selection) {
      input.value = dateKey(planDay);
      return;
    }
    const d = Math.round((Date.parse(input.value)-Date.parse(dateKey(0)))/86400000);
    if (Number.isSafeInteger(d)) jumpPlanDay(d);
  };
}

function jumpPlanDay(target) {
  if (page !== 'plan' || planView !== 'day' || target === planDay) return;
  if (Math.floor(target/7) === planWeek) return switchPlanDay(target);
  const key = dateKey(target);
  if (!/^[1-9]\d{3}-\d{2}-\d{2}$/.test(key) || key.slice(0,4) === '9999') return;
  animateSwap('.plan-content',target > planDay ? 1 : -1,() => {
    planWeek = Math.floor(target/7);
    planDay = target;
    render('view');
  },true);
}
function switchPlanWeek(delta) { jumpPlanDay(planDay+delta*7); }
function returnToday() { jumpPlanDay(0); }
window.addEventListener('resize', () => {
  if (activeMotion) finishMotion();
});


// A data refresh shouldn't close a detail the user is reading or move the matrix
// back to its first column. Navigation, in contrast, intentionally starts at the top.
function renderUpdates() {
  const main = $('main');
  const y = main.scrollTop;
  const x = $('.matrix-scroll')?.scrollLeft || 0;
  const shelf = $('.collection-rail')?.scrollLeft || 0;
  const reverse = $('.open-piece .turn-medal[aria-pressed=true]')?.closest('.open-piece').dataset.memento;
  const piles = new Set([...document.querySelectorAll('[data-stack][aria-expanded=true]')]
    .map(b => b.dataset.stack));
  const peek = $('.matrix-action[aria-expanded=true]')?.dataset;
  const opened = new Set([...document.querySelectorAll('#page [data-ref] details[open]')]
    .map(d => refKey(elementRef(d.closest('[data-ref]')))));
  render();
  if (opened.size) {
    document.querySelectorAll('#page [data-ref] details').forEach(d => {
      if (opened.has(refKey(elementRef(d.closest('[data-ref]'))))) d.open = true;
    });
  }
  if (piles.size) document.querySelectorAll('[data-stack]').forEach(b => {
    if (piles.has(b.dataset.stack)) b.setAttribute('aria-expanded','true');
  });
  if (peek) {
    const card = [...document.querySelectorAll('[data-peek]')].find(b =>
      b.dataset.ref === peek.ref && b.dataset.refDate === peek.refDate);
    if (card) readMatrix(card,false,true);
  }
  if (x && $('.matrix-scroll')) $('.matrix-scroll').scrollLeft = x;
  if (shelf && $('.collection-rail')) $('.collection-rail').scrollLeft = shelf;
  if (reverse && reverse === $('.open-piece')?.dataset.memento) $('.open-piece .turn-medal').click();
  main.scrollTop = y;
  syncPinned();
  const letter = $('.letter-front');
  if (letter) showLetter(letter.dataset.date,letter.dataset.active);
}
