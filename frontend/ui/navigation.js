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
            `<button data-nav="${id}"><span class="glyph">${icon(id)}</span>${title}</button>`,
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

function finishMotion() {
  activeMotion?.cancel();
  activeMotion = null;
}

// Render once. A rapid second tap interrupts the transition, never the action.
function animateSwap(selector, direction, mutate, resetScroll = false) {
  finishMotion();
  mutate();
  if (resetScroll) $('main').scrollTop = 0;
  syncPinned();
  const next = $(selector);
  if (!next?.animate || reducedMotion()) return;
  activeMotion = next.animate([
    { transform: `translateX(${direction * 12}px)`, opacity: .72 },
    { transform: 'translateX(0)', opacity: 1 },
  ], { duration: 210, easing: 'cubic-bezier(.18,.8,.25,1)' });
}

function switchPage(target) {
  if (target === page) return;
  const dir = navPages.indexOf(target) > navPages.indexOf(page) ? 1 : -1;
  animateSwap(
    '#page',
    dir,
    () => {
      page = target;
      if (target === 'growth') {
        growthEnter = true;
        growthOpen.clear();
        growthSelected = null;
      }
      render();
    },
    true,
  );
}
function render(keep = '') {
  releaseOrder();
  finishMotion();
  const root = $('#page');
  root.classList.toggle('quiet-day', Boolean(businessSnapshot) && page === 'today' &&
    !tasks().length && !dayEvents(0).length);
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
function switchPlanWeek(delta) {
  if (page !== 'plan' || planView !== 'day') return;
  animateSwap('.plan-content', delta, () => {
    planWeek += delta;
    planDay = planWeek * 7;
    render('view');
  });
}
window.addEventListener('resize', () => {
  if (activeMotion) finishMotion();
});

function returnToday() {
  if (planWeek) switchPlanWeek(-planWeek);
  else switchPlanDay(0);
}

// A data refresh shouldn't close a detail the user is reading or move the matrix
// back to its first column. Navigation, in contrast, intentionally starts at the top.
function renderUpdates() {
  const main = $('main');
  const y = main.scrollTop;
  const x = $('.matrix-scroll')?.scrollLeft || 0;
  const opened = new Set([...document.querySelectorAll('#page [data-ref] details[open]')]
    .map(d => refKey(elementRef(d.closest('[data-ref]')))));
  render();
  if (opened.size) {
    document.querySelectorAll('#page [data-ref] details').forEach(d => {
      if (opened.has(refKey(elementRef(d.closest('[data-ref]'))))) d.open = true;
    });
  }
  if (x && $('.matrix-scroll')) $('.matrix-scroll').scrollLeft = x;
  main.scrollTop = y;
  syncPinned();
  const letter = $('.letter-front');
  if (letter) showLetter(letter.dataset.date,letter.dataset.active);
}
