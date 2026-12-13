function focusCheck(id) {
  if (page !== 'today' || activeDialog || selection) return;
  const mark = [...document.querySelectorAll('[data-check]')].find(b => b.dataset.check === id);
  mark?.focus({preventScroll:true});
  return mark;
}

async function toggleAction(button) {
  if (businessBusy || selection || !button.isConnected) return;
  const task = tasks().find(t => t.id === button.dataset.check);
  if (!task) return;
  const recovery = checkRecovery(task);
  unresolvedChecks.delete(task.id);
  if (recovery?.synced) {
    // A newer snapshot has already supplied the current fact. Acknowledge
    // it without writing. A new deliberate tap can now change the fact.
    renderUpdates();
    focusCheck(task.id);
    notify(task.done ? '已保留完成记录' : '当前为未完成');
    return;
  }
  const revision = businessSnapshot.revision;
  const before = completedUnits();
  const hadGoal = goalMet();
  button.disabled = true;
  try {
    await commandBusiness(task.done ? 'undoComplete' : 'complete', {actionId:task.id});
  } catch (error) {
    if (error.unverified && tasks().some(t => t.id === task.id)) {
      unresolvedChecks.set(task.id, {revision, done:task.done});
      renderUpdates();
      if (!focusCheck(task.id)) notify('刚才的操作还没确认，请回到今日核对。');
      return;
    }
    notify(error.message);
    button.disabled = false;
    return;
  }
  // A response may arrive after the user has switched pages.
  renderUpdates();
  const mark = focusCheck(task.id);
  if (mark?.getAttribute('aria-pressed') === 'true') {
    mark.querySelector('.checkmark').classList.add('just-checked');
    // A long day can have more units than there is room for folds in
    // the heading. Its last completion still deserves the same arrival.
    if (!before.has(task.unit) && completedUnits().has(task.unit)) {
      document.querySelectorAll('.leafrow .filled').forEach(el => {
        if (el.dataset.unit === task.unit) el.classList.add('just-grown');
      });
      launchBoat(mark, task.unit, !hadGoal && goalMet());
    }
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
  if (controls.hidden) return;
  const {columns,visible} = scroller.dataset;
  const start = Math.round((columns-visible) * scroller.scrollLeft / max);
  const end = start + Number(visible);
  const label = `事项 ${start+1}${end === start+1 ? '' : '–'+end} / ${columns}`;
  const position = controls.querySelector('.matrix-position');
  if (position.textContent !== label) position.textContent = label;
  const meter = controls.querySelector('.matrix-meter i');
  meter.style.width = visible / columns * 100 + '%';
  meter.style.left = (1-visible/columns) * 100 * scroller.scrollLeft / max + '%';
}

// Only the columns pan sideways. Follow the main vertical scroll until
// the last concrete day so long actions never lose their subject headings.
function pinMatrix() {
  const frame = $('.matrix-scroll');
  if (!frame) return;
  const head = frame.querySelector('thead');
  const edge = $('.switcher').getBoundingClientRect().bottom;
  const controls = $('.matrix-navigation');
  const limit = frame.querySelector('.direction-start').getBoundingClientRect().top;
  const y = frame.getBoundingClientRect().top;
  const offset = Math.max(0, Math.min(edge + controls.offsetHeight - y, limit - y - head.offsetHeight));
  head.style.setProperty('--shift', Math.round(offset)+'px');
  head.classList.toggle('pinned', offset > 0);
}
$('main').addEventListener('scroll',pinMatrix,{passive:true});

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
  const visible = Math.max(1, Math.min(columns,Math.floor(available / minWidth)));
  scroller.dataset.visible = visible;
  scroller.dataset.columns = columns;
  $('.matrix-navigation').style.top = $('.switcher').offsetHeight + 'px';
  table.style.width = columns > visible ? (dayWidth + available * columns / visible) + 'px' : '100%';
  table.style.setProperty('--visible-width', available + 'px');
  syncMatrixControls();
  pinMatrix();
}
const matrixObserver = new ResizeObserver(fitMatrix);
function bindMatrix() {
  matrixObserver.disconnect();
  const scroller = $('.matrix-scroll');
  if (!scroller) return;
  matrixObserver.observe(scroller);
  matrixObserver.observe($('.switcher'));
  matrixObserver.observe(scroller.querySelector('thead'));
  fitMatrix();
  scroller.onscroll = syncMatrixControls;
  document.querySelectorAll('[data-column]').forEach(button => {
    button.onclick = () => scroller.scrollBy({
      left: +button.dataset.column * $('.matrix-group').offsetWidth,
      behavior: reducedMotion() ? 'instant' : 'smooth',
    });
  });
}

// Older Android WebViews report positions behind the tab bar as tappable.
// Bring the newly opened controls into the reading area. Never move a title
// between taps of a double-tap, or pull the user back after a manual scroll.
function revealTaskDetails(extra, waitForSecondTap = false) {
  if (!extra) return;
  const info = extra.closest('.task-info');
  const main = $('main');
  const y = main.scrollTop;
  const reveal = () => {
    if (!extra.isConnected || !extra.open || activeDialog || selection || Math.abs(main.scrollTop-y) > 1) return;
    const frame = main.getBoundingClientRect(), rect = info.getBoundingClientRect();
    const sticky = $('.sectiontitle') || $('.switcher');
    const room = rect.top - frame.top - (sticky?.offsetHeight || 0) - 10;
    const hidden = rect.bottom - frame.bottom + 16;
    const delta = Math.min(room, hidden);
    if (delta > 0) main.scrollBy({top:delta, behavior:reducedMotion() ? 'auto' : 'smooth'});
  };
  if (waitForSecondTap) setTimeout(reveal,430);
  else requestAnimationFrame(reveal);
}

function bindPage() {
  bindWater();
  bindLetterLink();
  bindOrder();
  bindTrail();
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
    if (!day) $('#input')?.focus({preventScroll:true});
  };
  const openPool = $('[data-open-pool]');
  if (openPool) openPool.onclick = () => {
    planView = 'pool';
    switchPage('plan');
  };
  document.querySelectorAll('[data-check]').forEach(b => {
    b.onclick = () => toggleAction(b);
    const retry = b.closest('.task')?.querySelector('.recover-check');
    if (retry) retry.onclick = () => toggleAction(b);
  });
  document.querySelectorAll('[data-edit]').forEach((b) => {
    let last = 0, opened = false, pendingClose;
    const extra = b.closest('.task-info')?.querySelector('.plan-card-extra') ||
      b.querySelector('.plan-card-extra');
    b.onclick = (e) => {
      if (
        selection ||
        (e.target.closest('summary,details,button') &&
          e.target.closest('summary,details,button') !== b)
      )
        return;
      const now = performance.now();
      const second = last && now - last < 420;
      clearTimeout(pendingClose);
      if (e.detail === 0 || second) {
        // Editing via a double tap must not leave behind a disclosure that
        // was closed when the user started the gesture.
        if (second && opened && extra) extra.open = false;
        last = 0;
        editTask(b.dataset.edit);
      } else {
        last = now;
        if (!extra) return;
        opened = !extra.open;
        if (opened) {
          extra.open = true;
          revealTaskDetails(extra,true);
        } else {
          // Near the bottom the browser would clamp scrollTop while folding
          // the details, moving the second tap onto a different action.
          const main = $('main');
          const room = main.scrollHeight - main.clientHeight - main.scrollTop;
          if (room >= extra.offsetHeight + 12) extra.open = false;
          else pendingClose = setTimeout(() => {
            if (extra.isConnected && !activeDialog && !selection) extra.open = false;
          },420);
        }
      }
    };
    if (b.tagName !== 'BUTTON')
      b.onkeydown = (e) => {
        if (!selection && e.target === b && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          editTask(b.dataset.edit);
        }
      };
  });
  document.querySelectorAll('#page .task-info.has-details').forEach(info => {
    const extra = info.querySelector('.plan-card-extra');
    if (!extra) return;
    extra.ontoggle = () => info.classList.toggle('revealed',extra.open);
    extra.querySelector('summary').onclick = () => {
      if (!extra.open && !selection) revealTaskDetails(extra);
    };
    if (info.closest('[data-edit]')) return;
    info.onclick = e => {
      if (selection || e.target.closest('button, details, [data-edit]')) return;
      extra.open = !extra.open;
      if (extra.open) revealTaskDetails(extra);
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
  bindMemories();
  if ($('.revisit-point')) $('.revisit-point').onclick = reviewStep;
  bindKeepsakes();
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
