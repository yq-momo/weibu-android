function advancePoolChat(t) {
  openChat(
    [
      {
        id: t.id,
        label: t.title,
        type: t.refType || 'pool',
        ...(businessSnapshot ? { revision: businessSnapshot.revision } : {}),
      },
    ],
    t.overdueDay ? `「${t.title}」原定在 ${t.overdueDay}，我想重新安排。` :
      t.question ? `关于「${t.title}」，我想补充：` :
      `我想${t.completedCount ? '继续' : '开始'}推进「${t.title}」。`,
    { type: 'advancePool' },
  );
}
function openPoolSchedule(t) {
  const revision = businessSnapshot.revision,
    today = businessSnapshot.today;
  openSheet(
    '安排日期',
    `<div class="panelbody">
      <p><strong>${esc(taskLabel(t))}</strong></p>
      <div class="edit-field">
        <label for="manualPlanDate">安排到哪一天</label>
        <input type="date" id="manualPlanDate" min="${esc(today)}" value="${esc(today)}" required>
      </div>
      <p>这条待办会单独占用一个行动单元。</p>
      <p id="manualPlanError" role="alert" hidden></p>
    </div>
    <div class="panel-actions">
      <button id="manualPlanAI">请 AI 协助</button>
      <button class="primary" id="manualPlanSave">确认安排</button>
    </div>`,
    'poolSchedule',
  );
  const input = $('#manualPlanDate'),
    saveBtn = $('#manualPlanSave'),
    aiBtn = $('#manualPlanAI'),
    error = $('#manualPlanError');
  const fail = (message) => {
    error.hidden = false;
    error.textContent = message;
  };
  const hasDirection = () => businessSnapshot.directions.some(d => d.date === input.value);
  input.oninput = input.onchange = () => {
    error.hidden = true;
    saveBtn.disabled = hasDirection();
    if (saveBtn.disabled) fail('这天已有推进方向，不能同时排具体行动。请选择其他日期，原方向会保留。');
  };
  input.oninput();
  aiBtn.onclick = () => {
    closeSheet(true);
    advancePoolChat(t);
  };
  saveBtn.onclick = async () => {
    if (businessBusy || hasDirection()) return;
    const day = input.value;
    if (!day || day < today || !input.checkValidity()) {
      fail('请选择今天或之后的日期。');
      return;
    }
    if (revision !== businessSnapshot?.revision || today !== businessSnapshot?.today) {
      fail('安排已更新，请关闭后重新打开此待办。');
      return;
    }
    const offset = (Date.parse(day) - Date.parse(today)) / 86400000;
    const occupied = new Set(planTasks(offset).map(t => t.unit).filter(Boolean));
    if (occupied.size >= 8) {
      fail('这一天的 8 个行动单元都已排满，请换一天或请 AI 协助调整。');
      return;
    }
    const unlock = lockSheet(saveBtn, '安排中…');
    try {
      await commandBusiness('schedule', { day, actionIds: [t.id], baseline: false });
      if (saveBtn.isConnected && activeDialog === 'poolSchedule') closeSheet(true);
      renderUpdates();
      notify('已安排至 ' + day);
    } catch (e) {
      if (saveBtn.isConnected) {
        fail(e.message);
        unlock();
      } else notify(e.message);
    }
  };
}

function resumeSubject(t) {
  const revision = businessSnapshot.revision;
  openSheet('恢复事项',`<div class="panelbody">
    <p><strong>${esc(t.title)}</strong></p>
    ${t.holdReason ? `<p>暂放原因　${esc(t.holdReason)}</p>` : ''}
    <p>恢复后会清除暂放原因。已有记录保留，不会自动排期。</p>
    <p role="alert" id="resume-error" hidden></p></div>
    <div class="panel-actions"><button id="keep-hold">继续暂放</button>
    <button class="primary" id="resume-subject">确认恢复</button></div>`,'resume');
  $('#keep-hold').onclick = () => closeSheet();
  const button = $('#resume-subject'), error = $('#resume-error');
  button.onclick = async () => {
    if (businessBusy || sheetWriting) return;
    error.hidden = true;
    const unlock = lockSheet(button,'恢复中…');
    try {
      if (revision !== businessSnapshot.revision) throw Error('事项已更新，请关闭后重新查看。');
      await commandBusiness('resume',{itemId:t.id});
      closeSheet(true);
      renderUpdates();
      notify('已恢复，下一步由你决定');
    } catch (e) {
      unlock();
      error.textContent = e.unverified ? '还没确认恢复结果，请稍后核对。' : e.message;
      error.hidden = false;
    }
  };
}

function editorFields(addToDay, standalone) {
  const adding = addToDay!==undefined;
  const due = adding || standalone ? `<div class="edit-field">
      <label for="editDue">行动截止日<small>选填，不改变计划日</small></label>
      <input id="editDue" type="date" min="1000-01-01" max="9998-12-31">
      <small class="mind-destination" id="dueTime" hidden></small>
    </div>` : '';
  const criterion = `<div class="edit-field">
      <label for="editCriterion">完成标准<small>选填</small></label>
      <textarea id="editCriterion" rows="1" placeholder="做到什么程度算完成？"></textarea>
    </div>`;
  const note = `<div class="edit-field">
      <label for="editNote">备注<small>选填</small></label>
      <textarea id="editNote" rows="1" placeholder="补充材料、地点或步骤"></textarea>
    </div>`;
  return `<div class="panelbody edit-body">
    <div class="edit-field">
      <label for="editTitle">行动名称</label>
      <textarea id="editTitle" rows="1" required aria-describedby="titleError" placeholder="想做哪件事？"></textarea>
      <p id="titleError" class="field-error" role="alert" hidden>请填写行动名称。</p>
    </div>
    ${!adding ? '' : `<div class="edit-field">
      <div class="duration-options" role="group" aria-label="保存到">
        <button type="button" id="quickToday" aria-pressed="${addToDay}" ${addToDay?'':'disabled'}>今天</button>
        <button type="button" id="quickLater" aria-pressed="${!addToDay}">待安排</button>
      </div>
      <small class="mind-destination" id="quickDestination" role="status"></small>
    </div>`}
    ${adding ? '' : criterion}
    <div class="edit-field">
      <label for="editMin">预计用时<small>留空表示待定</small></label>
      <div class="time-line">
        <input id="editMin" type="number" inputmode="numeric" min="1" step="1" placeholder="待定" aria-describedby="minError">
        <span>分钟</span>
      </div>
      <div class="duration-options" role="group" aria-label="常用时长">
        ${[15, 30, 45, 60].map(n => `<button type="button" data-min="${n}" aria-label="${n} 分钟">${n}</button>`).join('')}
      </div>
      <p id="minError" class="field-error" role="alert" hidden>请输入大于 0 的整数分钟，或留空表示待定。</p>
    </div>
    ${adding ? `<details class="mind-more-fields"><summary>补充截止日、完成标准或备注</summary>${due}${criterion}${note}</details>` : due + note}
  </div>
  <p class="edit-warning" id="editWarning" role="status" hidden></p>`;
}

// Keep a one-field edit visually attached to the value that opened it.
// The same form, validation, unsaved guard and command receipt handle a
// complete edit. The overlay only shields taps during a deliberate change.
const editLabels = {Title:'行动名称', Criterion:'完成标准', Min:'预计用时', Note:'备注'};
function positionField(sheet, anchor, control) {
  const overlay = $('#overlay');
  const place = () => {
    if (!control.isConnected) return;
    const height = overlay.clientHeight;
    const top = Math.max(6, Math.min(anchor.top - 54, height-sheet.offsetHeight-8));
    sheet.style.setProperty('--field-top', top + 'px');
  };
  const measure = new ResizeObserver(place);
  measure.observe(overlay);
  measure.observe(sheet);
  placedEdit = measure;
  place();
  control.focus({preventScroll:true});
  if (control.id === 'editMin') control.select();
  else control.setSelectionRange(control.value.length,control.value.length);
}

function editTask(id, field = null, origin = null) {
  const task = [...tasks(), ...Object.values(future).flat(), ...pool].find(x => x.id === id);
  if (!task || !editableAction(task)) return;
  taskForm(task,field,origin);
}

function openNewTask() {
  if (businessSnapshot && window.weibuDataAdapter.commands?.includes('mindControls')) taskForm(null);
}

function taskForm(existing,field=null,origin=null) {
  const creating = existing===null;
  const task = existing ?? {title:'',min:null};
  const id = task.id;
  const revision = businessSnapshot.revision;
  const day = businessSnapshot.today;
  const room = creating && mindDayInfo(0).groups<8;
  let today = room;
  dismissNotice('edit');
  const anchor = origin?.getBoundingClientRect();
  const single = field && editLabels[field] && anchor;
  openSheet(single ? editLabels[field] : creating ? '记待办' : '编辑待办', editorFields(creating?room:undefined,task.standalone), 'edit');
  const sheet = $('#sheet');
  sheet.dataset.mode = single ? 'field' : 'action';
  if (!single && !creating && task.standalone && canRemoveSingle(task))
    addRemoveControl(sheet,task,revision);
  if (single) {
    $('#overlay').classList.add('field-open');
    for (const row of sheet.querySelectorAll('.edit-field'))
      row.hidden = !row.querySelector('#edit' + field);
  }
  const title = $('#editTitle'), criterion = $('#editCriterion'),
    min = $('#editMin'), note = $('#editNote'), save = $('#saveEdit'),
    warning = $('#editWarning');

  // Compare the exact initial control values. A browser normalises CRLF in textareas.
  title.value = task.title;
  criterion.value = task.criterion || '';
  min.value = task.min ?? '';
  note.value = task.note || '';
  const due = $('#editDue');
  if (due) {
    due.value = (task.actionDue || '').slice(0,10);
    if (task.actionDue?.includes('T')) {
      $('#dueTime').hidden = false;
      $('#dueTime').textContent = '改日期会保留原截止时刻 ' + task.actionDue.slice(11);
    }
    due.oninput = () => validate();
  }
  const originalDay = due?.value;
  const initial = { title: title.value, criterion: criterion.value, note: note.value };
  function changes() {
    const patch = {};
    if (due && due.value !== originalDay)
      patch.dueAt = due.value ? due.value + (task.actionDue || '').slice(10) : null;
    if (title.value !== initial.title) patch.title = title.value;
    if (criterion.value !== initial.criterion) patch.completionCriterion = criterion.value || null;
    if (note.value !== initial.note) patch.note = note.value;
    const minutes = min.value === '' ? null : min.valueAsNumber;
    if (minutes !== task.min) patch.minutes = minutes;
    return patch;
  }
  const dirty = () => min.validity.badInput || Object.keys(changes()).length > 0;
  const warn = message => {
    warning.textContent = message;
    warning.hidden = false;
  };
  confirmClose = () => {
    if (!dirty()) return true;
    warn('有未保存的修改。请点保存，或点取消放弃修改。');
    return false;
  };
  function size(el) {
    el.style.height = 'auto';
    el.style.height = Math.min(148, el.scrollHeight + 2) + 'px';
  }
  function validate(show = false) {
    const validTitle = !!title.value.trim();
    const validMin = min.validity.valid && (!min.value || Number.isSafeInteger(min.valueAsNumber));
    for (const [el, err, ok] of [
      [title, $('#titleError'), validTitle],
      [min, $('#minError'), validMin],
    ]) {
      if (ok || show) {
        err.hidden = ok;
        el.setAttribute('aria-invalid', String(!ok));
      }
    }
    document.querySelectorAll('[data-min]').forEach(b =>
      b.setAttribute('aria-pressed', String(Number(b.dataset.min) === min.valueAsNumber && validMin)));
    save.disabled = !dirty() || (due && !due.validity.valid);
    return validTitle && validMin && (!due || due.validity.valid);
  }
  for (const el of [title, criterion, note, min]) {
    if (el !== min) size(el);
    el.oninput = () => {
      warning.hidden = true;
      if (el !== min) size(el);
      validate();
    };
  }
  for (const el of [title, min]) el.onblur = () => validate(true);
  document.querySelectorAll('[data-min]').forEach(b => b.onclick = () => {
    min.value = b.dataset.min;
    min.oninput();
  });
  if (creating) {
    $('.mind-more-fields').ontoggle = () => {
      if (criterion.isConnected) [criterion,note].forEach(size);
    };
    const choose = placeToday => {
      today = placeToday && room;
      $('#quickToday').setAttribute('aria-pressed',String(today));
      $('#quickLater').setAttribute('aria-pressed',String(!today));
      save.textContent = today?'加入今天':'先记下';
      $('#quickDestination').textContent = today ? '手动记到今天，无需连接 AI。'
        : (room?'':'今天已排满 8 组。')+'可在「规划 → 未定待办」里安排日期。';
    };
    $('#quickToday').onclick=()=>choose(true);
    $('#quickLater').onclick=()=>choose(false);
    choose(room);
    title.focus({preventScroll:true});
  }
  validate();
  if (single) positionField(sheet, anchor, $('#edit' + field));
  $('#cancel').onclick = () => closeSheet(true);
  sheet.onkeydown = e => {
    if (!e.isComposing && e.key === 'Enter' && (e.target === min || e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      if (!save.disabled) save.click();
    }
  };
  save.onclick = async () => {
    if (businessBusy || sheetWriting) return;
    if (!validate(true)) {
      (!title.value.trim() ? title : min).focus();
      return;
    }
    const conflict = creating ? '数据或日期已变化。请先检查待办列表，当前文字仍保留。'
      : '数据已更新，请重新打开该待办后编辑。当前文字仍保留。';
    if (revision !== businessSnapshot?.revision || day !== businessSnapshot?.today) return warn(conflict);
    const patch = changes();
    const unlock = lockSheet(save);
    try {
      if (creating) {
        await commandBusiness('mindControls',{kind:'quickTask',value:{...patch,day:today?day:null}});
      } else await commandBusiness('editAction', { actionId: id, ...patch });
      if (save.isConnected) closeSheet(true);
      renderUpdates();
      if (creating) {
        notify(today?'已加入今天':'已保存到规划的未定待办');
        return;
      }
      const matching = [...document.querySelectorAll('[data-owner]')].find(el =>
        el.dataset.owner === id && el.dataset.field === field && el.getClientRects().length);
      const edited = matching || [...document.querySelectorAll('[data-edit]')].find(el => el.dataset.edit === id);
      edited?.focus({ preventScroll: true });
      notify('已保存','edit');
    } catch (error) {
      unlock();
      warn(revision === businessSnapshot?.revision ? error.message : conflict);
    }
  };
}
