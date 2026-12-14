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
    offerMindResult(task,mark);
    if (!before.has(task.unit) && completedUnits().has(task.unit)) {
      document.querySelectorAll('.fold-strip .lit').forEach(el => {
        if (el.dataset.unit === task.unit) el.classList.add('just-grown');
      });
      launchBoat(mark, task.unit, !hadGoal && goalMet());
    }
  } else if (mark) notify('已撤销完成');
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
  if ($('.garden')) mountReach();
  else {
    mountRiver($('#page .landing .river-scene'));
    bindWater();
  }
  bindLetterLink();
  bindOrder();
  bindTrail();
  bindMatrix();
  const settingsButton = $('#settings');
  if (settingsButton) settingsButton.onclick = settings;
  bindMindDay();
  bindRescheduling();
  bindEventEditor();
  const jump = $('[data-return-today]');
  if (jump) jump.onclick = returnToday;
  const chat = $('[data-open-chat]');
  if (chat) chat.onclick = () => {
    if (selection) return;
    const day = $('.day-reference');
    openChat(day ? [elementRef(day)] : []);
    if (!day) $('#input')?.focus({preventScroll:true});
  };
  const planToday = $('[data-plan-today]');
  if (planToday) planToday.onclick = () => {
    planView = 'day';
    planDay = planWeek = 0;
    switchPage('plan');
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
  document.querySelectorAll('[data-edit]:not([data-peek])').forEach((b) => {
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
      if (!second && e.detail && extra?.open && b.matches('.task-name')) {
        editTask(b.dataset.edit,'Title',b);
        return;
      }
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
    // Native toggle fires in a later task. Update the heading and the
    // condensed fields together before the first layout used to reveal them.
    const title = info.querySelector('[data-full]');
    new MutationObserver(() => {
      info.classList.toggle('revealed',extra.open);
      if (title) title.textContent = extra.open ? title.dataset.full : title.dataset.short;
    }).observe(extra, {attributes:true, attributeFilter:['open']});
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
  document.querySelectorAll('[data-field][data-owner]').forEach(b => {
    b.onclick = e => {
      e.stopPropagation();
      if (!selection && !activeDialog) editTask(b.dataset.owner,b.dataset.field,b);
    };
  });
  document.querySelectorAll('[data-detail-edit]').forEach(
    (b) =>
      (b.onclick = () => {
        if (!selection) editTask(b.dataset.detailEdit);
      }),
  );
  bindCalendar();
  document
    .querySelectorAll('[data-view]')
    .forEach((b) => (b.onclick = () => switchPlanView(b.dataset.view)));
  document
    .querySelectorAll('[data-day]')
    .forEach((b) => (b.onclick = () => switchPlanDay(+b.dataset.day)));
  bindMemories();
  if ($('.revisit-point')) $('.revisit-point').onclick = reviewStep;
  bindKeepsakes();
  mountMarsh();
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
        if (selection) return;
        const item = reviewChoices.find((x) => x[0] === b.dataset.reviewKind);
        if (!item) return;
        const prompt = !growthReach ? item[2] : item[0] === 'period' ?
          '我想回看'+weekLabel(growthReach)+'的行动与进展。' : item[0] === 'state' ?
            '我想回看'+weekLabel(growthReach)+'的状态变化和应对方式。' : item[2];
        growthChat([], prompt, {
          type: 'review',
          kind: item[0],
          ...(['period', 'state'].includes(item[0])
            ? { suggestedRange: { startDate: dateKey(growthReach-6), endDate: dateKey(growthReach) } }
            : {}),
        });
      }),
  );
  if ($('#collaborationReflection'))
    $('#collaborationReflection').onclick = async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (chatRequest || selection) return;
      openChat();
      const reader = $('#messages'), room = state.conversationId;
      try {
        const r = await fetch('/api/reflections', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({conversationId:room}),
        });
        if (!r.ok) throw Error('暂时无法发起反思');
        const out = await r.json();
        if (reader !== $('#messages') || room !== state.conversationId || $('#sheet').dataset.panel) return;
        if (window.WeibuQueueUI && out.conversationId && out.conversationId !== room) {
          chooseConversation(out.conversationId);
          if (state.conversationId === out.conversationId) notify('已回到正在自省的聊天');
        }
        await refreshReflectionHistory();
      } catch (e) {
        notify(e.message);
      }
    };
  if ($('#growthDefine'))
    $('#growthDefine').onclick = () =>
      growthChat([], '有件事想让你多了解我一点。', { type: 'definePreference' });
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
          else if (t.paused && window.weibuDataAdapter.commands?.includes('resume')) resumeSubject(t);
          else advancePoolChat(t);
        }
      }),
  );
  document
    .querySelectorAll('[data-nav]')
    .forEach((b) => (b.onclick = () => switchPage(b.dataset.nav)));
}
