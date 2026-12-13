// The boundary is a count of whole units in a complete day. Changing it
// never moves a row or changes the membership of a unit already in progress.
function goalBoundaries({groups, baselineCount}) {
  return Array.from({length:groups.length + 1}, (_,end) =>
    groups.every((group,i) => !group.locked || (i < end) === (i < baselineCount)));
}

function canChangeGoal(order, offset) {
  return offset >= 0 && window.weibuDataAdapter.commands?.includes('reorderPlan') &&
    goalBoundaries(order).filter(Boolean).length > 1;
}

function goalButton(order, offset) {
  if (!canChangeGoal(order,offset)) return '';
  return `<button data-change-goal aria-label="调整${dateLabel(offset)}的基本目标">
    ${order.baselineCount ? '调整目标' : '设基本目标'}${icon('right',15)}</button>`;
}

function openGoalEditor() {
  if (selection || activeDialog || businessBusy || page !== 'plan' || planView !== 'day' || planDay < 0) return;
  const adapter = window.weibuDataAdapter;
  const day = dateKey(planDay);
  const {revision,today,orders} = businessSnapshot;
  const order = orders[day];
  if (!order || !canChangeGoal(order,planDay)) return;
  const {groups,baselineCount:original} = order;
  const unitIds = groups.map(g => g.id);
  const allowed = goalBoundaries(order);
  const complete = n => n > 0 && groups.slice(0,n).every(g => g.members.every(t => t.done));
  const options = allowed.map((valid,n) => {
    const group = groups[n-1];
    const titles = group ? group.members.map(t => `<span>${esc(t.title)}</span>`).join('') :
      '<span>暂不设基本目标</span>';
    const part = group?.members.every(t => t.done) ? '已完成' :
      group?.locked ? '已开始' : group?.members.length > 1 ? '同一组' : '';
    return `<button data-until="${n}"${valid ? '' : ' disabled'}>
      <span class="edge-number">${n ? String(n).padStart(2,'0') : '—'}</span>
      <span class="edge-names">${titles}${part ? `<small>${part}</small>` : ''}</span>
      <span class="edge-mark" aria-hidden="true">${icon('check',15)}</span></button>`;
  }).join('');
  openSheet(dateLabel(planDay) + ' 基本目标',
    `<div class="panelbody goal-editor">
      <p id="edge-instructions">选到哪一组，基本目标就到哪里。${groups.some(g => g.locked) ? '已开始的行动留在原来的区域。' : ''}</p>
      <div class="goal-options" role="group" aria-labelledby="edge-instructions">${options}</div>
    </div>
    <div class="boundary-preview" role="status">
      <span id="edge-count"></span><p id="edge-impact"></p>
    </div>
    <div class="panel-actions goal-actions">
      <button id="keepGoal">取消</button><button id="setGoal" class="primary">确认调整</button>
    </div>`,'goal');

  const save = $('#setGoal'), impact = $('#edge-impact'), count = $('#edge-count');
  const buttons = [...document.querySelectorAll('[data-until]')];
  let end = original;
  function preview(n) {
    if (!allowed[n] || sheetWriting) return;
    end = n;
    buttons.forEach((b,i) => {
      b.setAttribute('aria-pressed', String(i === n));
      b.classList.toggle('included', i > 0 && i <= n);
    });
    const diff = n-original;
    const reopening = diff > 0 && complete(original);
    count.textContent = !diff ? (n ? `当前目标为前 ${n} 个单元` : '暂未设基本目标') :
      `基本目标  ${original} → ${n} 个单元`;
    impact.classList.toggle('caution',reopening);
    impact.textContent = !diff ? '调整目标会保留原来的行动顺序。' :
      reopening ? '已达成的目标将回到进行中。原有的完成记录会保留。' :
      !n ? '这天的行动都会保留，不再设达标线。' :
      complete(n) ? '这些行动已完成，调整后即达标。' :
      diff < 0 ? `有 ${-diff} 个单元留到有余力时再做。` : `新增 ${diff} 个单元到基本目标。`;
    save.disabled = !diff;
    save.textContent = reopening ? '确认扩大目标' : !n && diff ? '确认取消目标' : '确认调整';
  }
  buttons.forEach((b,i) => b.onclick = () => preview(i));
  $('#keepGoal').onclick = () => closeSheet();
  preview(original);

  const fresh = () => adapter === window.weibuDataAdapter && revision === businessSnapshot?.revision &&
    today === businessSnapshot.today && day === dateKey(planDay) &&
    JSON.stringify(order) === JSON.stringify(businessSnapshot.orders[day]);
  function stale() {
    impact.classList.add('caution');
    impact.textContent = '安排已更新，请关闭后重新查看。';
    buttons.forEach(b => { b.disabled = true; });
    save.disabled = true;
  }
  save.onclick = async () => {
    if (sheetWriting || businessBusy || end === original || !allowed[end]) return;
    if (!fresh()) return stale();
    const unlock = lockSheet(save,'保存中…');
    try {
      await commandBusiness('reorderPlan',{day,unitIds,baselineCount:end});
    } catch (error) {
      if (!save.isConnected) return;
      unlock();
      if (!fresh()) return stale();
      impact.classList.add('caution');
      impact.textContent = '未能确认修改。' + error.message;
      return;
    }
    const saved = businessSnapshot.orders[day];
    const matches = saved?.baselineCount === end && unitIds.length === saved.groups.length &&
      saved.groups.every((g,i) => g.id === unitIds[i]);
    if (save.isConnected && activeDialog === 'goal') closeSheet(true);
    renderUpdates();
    if (page === 'plan' && planView === 'day' && day === dateKey(planDay))
      $('[data-change-goal]')?.focus({preventScroll:true});
    notify(matches ? (end ? '基本目标已调整' : '已取消这天的基本目标') : '安排有更新，请核对当前目标。');
  };
}
