// Start only from the current complete order, never an old receipt or a
// guessed parent. The backend owns membership, protection and the revision.
function livePlacement(unit, action) {
  if (!businessSnapshot || !unit) return null;
  for (const [day, order] of Object.entries(businessSnapshot.orders)) {
    const group = order.groups.find(g=>g.id===unit);
    if (group && group.members.some(t=>t.id===action)) return {day,group};
  }
  return null;
}

function canReschedule(unit,action) {
  const current = livePlacement(unit,action);
  const commands = window.weibuDataAdapter.commands;
  return current && current.day>=businessSnapshot.today && !current.group.locked &&
    commands?.includes('moveUnit') && commands.includes('unschedule');
}

function bindRescheduling() {
  document.querySelectorAll('#page [data-reschedule]').forEach(button=>{
    button.onclick = () => {
      if (selection || activeDialog || businessBusy) return;
      const {reschedule,forAction} = button.dataset;
      if (canReschedule(reschedule,forAction)) changeActionDay(reschedule,forAction);
    };
  });
}

function changeActionDay(unitId,id) {
  const original = livePlacement(unitId,id);
  const {revision,today} = businessSnapshot;
  const adapter = window.weibuDataAdapter;
  const {day:source,group} = original;
  const many = group.members.length>1;
  const next = source===today ? dateKey(1) : today;
  const available = [0,1,2].filter(i=>dateKey(i)!==source);
  const due = group.members.map(t=>t.itemDue || t.actionDue).filter(validDeadline)
    .map(v=>v.slice(0,10)).sort()[0];
  const info = group.members.map(t=>
    `<li>${esc(t.title)}<small>${esc(taskDuration(t))}</small></li>`).join('');
  openSheet(many ? '整组改期' : '调整日期',`<div class="panelbody move-day">
    <p>原安排在 ${esc(source)}${group.base?'，属于基本目标':''}。</p>
    <ul>${info}</ul>
    <div class="edit-field">
      <label for="moveDate">${many ? '这组行动一起移到' : '移到'}</label>
      <input type="date" id="moveDate" value="${esc(next)}" min="${esc(today)}" max="9998-12-31" required>
      <div class="duration-options" role="group" aria-label="选择新安排">
        ${available.map(i=>`<button type="button" data-move-day="${dateKey(i)}">${['今天','明天','后天'][i]}</button>`).join('')}
        <button type="button" data-move-day="">待安排</button>
      </div>
    </div>
    <p id="moveImpact" role="status"></p>
    <p id="moveError" role="alert" hidden></p>
    </div><div class="panel-actions">
      <button id="moveCancel">保留原安排</button>
      <button id="moveSave" class="primary">确认改期</button>
    </div>`,'move-day');
  const input = $('#moveDate'), save = $('#moveSave'), error = $('#moveError');
  const choices = [...document.querySelectorAll('#sheet [data-move-day]')];
  const fresh = () => businessSnapshot.revision===revision && businessSnapshot.today===today &&
    window.weibuDataAdapter===adapter && canReschedule(unitId,id);
  let back = false;
  function fail(message) {
    error.textContent = message;
    error.hidden = false;
    save.disabled = true;
    return false;
  }
  function preview() {
    const day = back ? null : input.value;
    choices.forEach(b=>b.setAttribute('aria-pressed',String(back ? !b.dataset.moveDay : day && day===b.dataset.moveDay)));
    save.textContent = back ? '退回待安排' : many ? '整组改期' : '确认改期';
    const impact = $('#moveImpact');
    impact.textContent = '';
    if (!fresh()) return fail('计划有变化，请关闭后重新查看。');
    if (!back && (!day || day<today || !input.checkValidity())) return fail('请选择今天或之后的日期。');
    if (day===source) return fail('这就是原来的日期。');
    if (day && businessSnapshot.directions.some(row=>row.date===day))
      return fail('这天已有推进方向，请另选一天。');
    const notes = [];
    if (back) notes.push(many?'保留每条待办，之后可以分开安排。':'保留待办，之后可以再排。');
    else {
      const offset = (Date.parse(day)-Date.parse(today))/86400000;
      const {groups,floor,base,total,cap,unknown} = mindDayInfo(offset);
      if (groups>=8) return fail('这天已经排满 8 组，请另选一天。');
      notes.push(floor!=null && groups<floor && base===groups ?
        '按这天的设置，加入基本目标。' : '放在这天已有行动的末尾。');
      if (due && day>due) notes.push('新安排会晚于原截止日 '+due+'。');
      if (cap!=null) {
        const sum = total+group.members.reduce((n,t)=>n+(t.min??0),0);
        if (sum>cap) notes.push('预计超出可用时间 '+(sum-cap)+' 分钟。');
        else if (unknown || group.members.some(t=>t.min==null)) notes.push('还有未估时的行动。');
      }
    }
    if (group.base) notes.push('原日期的基本行动会少一组。');
    if (due) notes.push('截止日不变。');
    impact.textContent = notes.join('');
    error.hidden = true;
    save.disabled = false;
    return true;
  }
  for (const b of choices) b.onclick = () => {
    if (sheetWriting) return;
    back = !b.dataset.moveDay;
    input.value = b.dataset.moveDay;
    preview();
  };
  input.oninput = input.onchange = () => { back=false; preview(); };
  $('#moveCancel').onclick = () => closeSheet(true);
  save.onclick = async () => {
    if (sheetWriting || businessBusy || !preview()) return;
    const day = back ? null : input.value;
    const unlock = lockSheet(save,'保存中…');
    try {
      await commandBusiness(day?'moveUnit':'unschedule', day?{unitId,day}:{unitId});
      if (save.isConnected) closeSheet(true);
      renderUpdates();
      notify(day?'已移到 '+day:'已退回待安排，待办还在');
    } catch(e) {
      if (!save.isConnected) return;
      unlock();
      if (preview()) {
        error.textContent = e.message || '没能确认这次修改，请重试。';
        error.hidden = false;
      }
    }
  };
  preview();
}

// A removal is scoped to a single independent to-do. Moving an entire
// group or deleting a project requires its own, fully described action.
function canRemoveSingle(task) {
  if (!task.standalone || !editableAction(task) || task.overdueDay ||
      !window.weibuDataAdapter.commands?.includes('deleteAction')) return false;
  if (!task.unit) return true;
  const saved = livePlacement(task.unit,task.id);
  return saved && saved.day>=businessSnapshot.today && !saved.group.locked && saved.group.members.length===1;
}

function addRemoveControl(sheet,task,revision) {
  const control = document.createElement('button');
  control.type = 'button';
  control.className = 'remove-one';
  control.textContent = '删除这条待办';
  control.onclick = () => {
    if (businessBusy || sheetWriting || (confirmClose && !confirmClose())) return;
    if (revision!==businessSnapshot.revision || !canRemoveSingle(task))
      return notify('待办有变化，请关闭后重新查看。');
    const original = livePlacement(task.unit,task.id);
    const today = businessSnapshot.today, adapter = window.weibuDataAdapter;
    openSheet('删除待办',`<div class="panelbody move-day">
      <p><strong>${esc(task.title)}</strong></p>
      <p>${original ? '也会从 '+esc(original.day)+' 的安排中移除。' : ''}删除后无法在页面恢复。</p>
      <p role="alert" id="removeError" hidden></p>
      </div><div class="panel-actions">
        <button id="keepOne">保留待办</button><button class="primary" id="removeOne">确认删除</button>
      </div>`,'remove-one');
    $('#keepOne').onclick = () => closeSheet(true);
    const save = $('#removeOne');
    save.onclick = async () => {
      if (businessBusy || sheetWriting) return;
      const unlock = lockSheet(save,'删除中…');
      try {
        if (revision!==businessSnapshot.revision || today!==businessSnapshot.today ||
            adapter!==window.weibuDataAdapter || !canRemoveSingle(task))
          throw Error('待办有变化，请关闭后重新查看。');
        await commandBusiness('deleteAction',{actionId:task.id});
        if (save.isConnected) closeSheet(true);
        renderUpdates();
        notify('已删除这条待办');
      } catch(e) {
        if (!save.isConnected) return;
        unlock();
        $('#removeError').textContent=e.message;
        $('#removeError').hidden=false;
      }
    };
  };
  sheet.querySelector('.edit-body').append(control);
}
