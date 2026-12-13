async function toggleAction(button) {
  if (businessBusy || selection) return;
  const task = tasks().find(t => t.id === button.dataset.check);
  if (!task) return;
  const before = completedUnits();
  button.disabled = true;
  try {
    await commandBusiness(task.done ? 'undoComplete' : 'complete', {actionId:task.id});
  } catch (error) {
    notify(error.message);
    button.disabled = false;
    return;
  }
  // A response may arrive after the user has switched pages.
  renderUpdates();
  if (page !== 'today' || activeDialog || selection) return;
  const mark = [...document.querySelectorAll('[data-check]')].find(b => b.dataset.check === task.id);
  mark?.focus({preventScroll:true});
  if (mark?.getAttribute('aria-pressed') === 'true') {
    mark.querySelector('.checkmark').classList.add('just-checked');
    document.querySelectorAll('.leafrow .filled').forEach(el => {
      if (!before.has(el.dataset.unit)) el.classList.add('just-grown');
    });
  } else if (mark) notify('已撤销完成');
}

function syncMatrixControls() {
  const scroller = $('.matrix-scroll');
  const controls = $('.matrix-navigation');
  if (!scroller || !controls) return;
  const max = scroller.scrollWidth - scroller.clientWidth;
  controls.hidden = max < 2;
  $('[data-column="-1"]').disabled = scroller.scrollLeft < 2;
  $('[data-column="1"]').disabled = scroller.scrollLeft > max - 2;
}

// Fit a whole number of item columns so the last title stays readable.
// The direction rows span the week and remain visible while the items scroll.
function fitMatrix() {
  const scroller = $('.matrix-scroll');
  if (!scroller || !scroller.clientWidth) return;
  const table = scroller.querySelector('table');
  // Older WebViews apply the Android text scale to glyphs independently of rem.
  const dateLabels = table.querySelectorAll('.matrix-date span, .matrix-date small');
  const longest = Math.max(0, ...Array.from(dateLabels, node => node.offsetWidth));
  scroller.style.setProperty('--label-width', (longest + 8) + 'px');
  const dayWidth = table.querySelector('.matrix-corner').offsetWidth;
  const available = scroller.clientWidth - dayWidth;
  const columns = table.querySelectorAll('.matrix-group').length;
  const style = getComputedStyle(table);
  const minWidth = Math.max(parseFloat(style.getPropertyValue('--min-item-width')), parseFloat(style.fontSize) * 7);
  const visible = Math.max(1, Math.floor(available / minWidth));
  table.style.width = columns > visible ? (dayWidth + available * columns / visible) + 'px' : '100%';
  table.style.setProperty('--visible-width', available + 'px');
  syncMatrixControls();
}
const matrixObserver = new ResizeObserver(fitMatrix);
function bindMatrix() {
  matrixObserver.disconnect();
  const scroller = $('.matrix-scroll');
  if (!scroller) return;
  matrixObserver.observe(scroller);
  fitMatrix();
  scroller.onscroll = syncMatrixControls;
  document.querySelectorAll('[data-column]').forEach(button => {
    button.onclick = () => scroller.scrollBy({
      left: +button.dataset.column * $('.matrix-group').offsetWidth,
      behavior: reducedMotion() ? 'instant' : 'smooth',
    });
  });
}

function bindPage() {
  bindMatrix();
  const settingsButton = $('#settings');
  if (settingsButton) settingsButton.onclick = settings;
  const jump = $('[data-return-today]');
  if (jump) jump.onclick = returnToday;
  const chat = $('[data-open-chat]');
  if (chat) chat.onclick = () => {
    if (selection) return;
    const day = $('.day-reference');
    openChat(day ? [elementRef(day)] : []);
  };
  document.querySelectorAll('[data-check]').forEach(b => b.onclick = () => toggleAction(b));
  document.querySelectorAll('[data-edit]').forEach((b) => {
    let last = 0;
    b.onclick = (e) => {
      if (
        selection ||
        (e.target.closest('summary,details,button') &&
          e.target.closest('summary,details,button') !== b)
      )
        return;
      let now = performance.now();
      if (e.detail === 0 || (last && now - last < 420)) {
        last = 0;
        editTask(b.dataset.edit);
      } else last = now;
    };
    if (b.tagName !== 'BUTTON')
      b.onkeydown = (e) => {
        if (!selection && e.target === b && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          editTask(b.dataset.edit);
        }
      };
  });
  document.querySelectorAll('[data-detail-edit]').forEach(
    (b) =>
      (b.onclick = () => {
        if (!selection) editTask(b.dataset.detailEdit);
      }),
  );
  document.querySelectorAll('[data-week]').forEach(b => b.onclick = () => switchPlanWeek(+b.dataset.week));
  document
    .querySelectorAll('[data-view]')
    .forEach((b) => (b.onclick = () => switchPlanView(b.dataset.view)));
  document
    .querySelectorAll('[data-day]')
    .forEach((b) => (b.onclick = () => switchPlanDay(+b.dataset.day)));
  document.querySelectorAll('[data-grow-day]').forEach((b) => {
    const fn = () => selectGrowthDay(+b.dataset.growDay);
    b.onclick = fn;
    b.onkeydown = (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        fn();
      }
    };
  });
  document.querySelectorAll('[data-growth-panel]').forEach((d) =>
    d.addEventListener('toggle', () => {
      const id = d.dataset.growthPanel;
      if (!d.isConnected) return;
      if (!d.open) {
        growthOpen.delete(id);
        return;
      }
      if (growthOpen.has(id)) return;
      growthOpen.add(id);
      // Reveal the choices without hiding the summary of a very tall panel.
      const main = $('main');
      const box = d.getBoundingClientRect();
      const frame = main.getBoundingClientRect();
      const delta = Math.min(box.bottom - frame.bottom + 12, box.top - frame.top - 8);
      if (delta > 0 && !activeDialog)
        main.scrollBy({top: delta, behavior: reducedMotion() ? 'instant' : 'smooth'});
    }),
  );
  document.querySelectorAll('[data-review-kind]').forEach(
    (b) =>
      (b.onclick = () => {
        const item = reviewChoices.find((x) => x[0] === b.dataset.reviewKind);
        if (!item) return;
        growthChat([], item[2], {
          type: 'review',
          kind: item[0],
          ...(['period', 'state'].includes(item[0])
            ? { suggestedRange: { startDate: dateKey(-6), endDate: dateKey(0) } }
            : {}),
        });
      }),
  );
  if ($('#collaborationReflection'))
    $('#collaborationReflection').onclick = async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (chatRequest) return;
      openChat();
      try {
        const r = await fetch('/api/reflections', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: '{}',
        });
        if (!r.ok) throw Error('暂时无法发起反思');
        await refreshReflectionHistory();
      } catch (e) {
        notify(e.message);
      }
    };
  if ($('#growthDefine'))
    $('#growthDefine').onclick = () =>
      growthChat([], '我想补充或纠正你对我的理解。', { type: 'definePreference' });
  document.querySelectorAll('[data-correct-pref]').forEach(
    (b) =>
      (b.onclick = () => {
        const el = b.closest('[data-ref]');
        if (el)
          growthChat([elementRef(el)], '我想纠正微步对我的这条理解。', {
            type: 'correctPreference',
          });
      }),
  );
  document.querySelectorAll('[data-start]').forEach(
    (b) =>
      (b.onclick = () => {
        let t = pool.find((x) => x.id === b.dataset.start);
        if (t) {
          if (
            !t.pendingItem &&
            !t.overdueDay &&
            window.weibuDataAdapter.commands?.includes('schedule')
          )
            openPoolSchedule(t);
          else advancePoolChat(t);
        }
      }),
  );
  document
    .querySelectorAll('[data-nav]')
    .forEach((b) => (b.onclick = () => switchPage(b.dataset.nav)));
}
