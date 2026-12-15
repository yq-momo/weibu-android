// A timetable row may be only today's slice. Edits always address the
// original event. Keep wall clocks in its own zone until the server checks
// that the selected civil times exist and are unambiguous.
function bindEventEditor() {
  document.querySelectorAll('#page [data-new-event],#page [data-edit-event]').forEach(b=>{
    b.onclick = () => {
      if (selection || activeDialog || businessBusy || !b.isConnected) return;
      const d = Number(b.dataset.newEvent ?? b.dataset.eventDay);
      const event = dayEvents(d).find(x=>x.id===b.dataset.editEvent);
      if (b.dataset.editEvent && !event) return notify('日程有变化，请重新查看。');
      eventForm(dateKey(d),event);
    };
  });
}

function eventForm(day,event) {
  const {today,revision,raw} = businessSnapshot;
  const adapter = window.weibuDataAdapter;
  const zone = event?.timeZone || raw.timeZone;
  const dateFields = (key,label,at) => `<fieldset class="edit-field event-clock">
    <legend>${label}</legend>
    <div>
      <input type="date" aria-label="${label}日期" id="${key}Date" min="1000-01-01" max="9998-12-31"
        value="${esc(at ? at.slice(0,10) : day)}" required>
      <input type="time" aria-label="${label}时间" id="${key}Time" value="${esc(at?.slice(11,16) || '')}" required>
    </div>
  </fieldset>`;
  openSheet(event ? '编辑日程' : '记日程',`<div class="panelbody edit-body event-editor">
    <div class="edit-field">
      <label for="eventTitle">日程名称</label>
      <textarea id="eventTitle" rows="1" required placeholder="例如，选题会"></textarea>
    </div>
    ${dateFields('start','开始',event?.startAt)}
    ${dateFields('end','结束',event?.endAt)}
    <p class="event-zone">${zone==='Asia/Shanghai'?'北京时间':'时区 · '+esc(zone)}${event && event.startAt.slice(0,10)!==event.endAt.slice(0,10)
      ? '。这是跨天日程，修改会更新整场。':''}</p>
    <div class="edit-field">
      <label for="eventWhere">地点<small>选填</small></label>
      <textarea id="eventWhere" rows="1" maxlength="300"></textarea>
    </div>
    <div class="edit-field">
      <label for="eventNote">备注<small>选填</small></label>
      <textarea id="eventNote" rows="2" maxlength="2000"></textarea>
    </div>
    ${event && adapter.commands?.includes('cancelCalendar') ?
      '<button type="button" id="eventRemove" class="remove-one">取消这场日程</button>' : ''}
    </div>
    <p id="eventMessage" role="status" hidden></p>
    <div class="panel-actions">
      <button id="eventBack">返回</button>
      <button id="eventSave" class="primary">保存日程</button>
    </div>`,'calendar-editor');
  const title=$('#eventTitle'), place=$('#eventWhere'), note=$('#eventNote');
  let message=$('#eventMessage');
  const remove=$('#eventRemove'), back=$('#eventBack'), save=$('#eventSave');
  title.value=event?.title || '';
  place.value=event?.location || '';
  note.value=event?.note || '';
  const start=$('#startDate'), end=$('#endDate');
  const values = () => ({
    title:title.value.trim(),location:place.value.trim()||null,note:note.value.trim()||null,
    startsLocal:start.value+'T'+$('#startTime').value,endsLocal:end.value+'T'+$('#endTime').value,
  });
  const initial=values();
  const changed = () => Object.fromEntries(Object.entries(values()).filter(([key,v])=>v!==initial[key]));
  const dirty = () => Object.keys(changed()).length>0;
  const fresh = () => businessSnapshot.revision===revision && businessSnapshot.today===today &&
    window.weibuDataAdapter===adapter;
  const updatedNotice = '记录已更新，请关闭后重新打开。';
  const notice = (text,problem=false) => {
    message.textContent=text;
    message.hidden=!text;
    message.classList.toggle('invalid',problem);
  };
  const fields = [...document.querySelectorAll('.event-editor input,.event-editor textarea')];
  function refresh() {
    const touched=dirty(), {startsLocal:a,endsLocal:b}=values();
    const missing = fields.some(el=>!el.validity.valid) || !title.value.trim();
    // Preserve a sub-minute or repeated-time interval if only text changed.
    const timeChanged = !event || a!==initial.startsLocal || b!==initial.endsLocal;
    const stale = !fresh();
    const invalid = !missing && timeChanged && b<=a;
    save.disabled = stale || !touched || missing || invalid;
    if (remove) remove.disabled=touched || stale;
    back.textContent=touched ? '放弃修改' : '返回';
    let hint='';
    if (stale) hint=updatedNotice;
    else if (invalid) hint='结束要晚于开始。跨天时请改结束日期。';
    else if (!missing && (end.value<today || start.value>dateKey(6)))
      hint='日程在当前七天之外，保存后暂时不会显示。';
    notice(hint,stale||invalid);
    return !save.disabled;
  }
  confirmClose = () => {
    if (!dirty()) return true;
    notice('还有未保存的修改，请点保存或放弃修改。',true);
    return false;
  };
  let lastStart = start.value;
  for (const el of fields) el.oninput=el.onchange=()=>{
    if (el===start && start.value && start.checkValidity()) {
      if (end.value===lastStart) end.value=start.value;
      lastStart=start.value;
    }
    refresh();
  };
  back.onclick=()=>closeSheet(true);
  const commit = async (kind,payload,button) => {
    if (sheetWriting || businessBusy) return;
    if (!fresh()) return notice(updatedNotice,true);
    const unlock = lockSheet(button);
    try {
      await commandBusiness(kind,payload);
      if (!button.isConnected) return;
      closeSheet(true);
      renderUpdates();
      const cancel=kind==='cancelCalendar';
      if (!cancel && zone===raw.timeZone) {
        const offset=(Date.parse(payload.startsLocal?.slice(0,10)||day)-Date.parse(today))/86400000;
        if (offset>=0 && offset<=6) jumpPlanDay(offset);
      }
      notify(cancel?'已取消这场日程':'日程已保存');
    } catch (e) {
      if (!button.isConnected) return;
      unlock();
      if (save.isConnected) refresh();
      notice(!fresh()?updatedNotice:e.unverified?'还没确认保存结果，请重试或重新查看。':
        e.message||'请核对日程时间。',true);
    }
  };
  save.onclick=()=>{
    if (sheetWriting || !refresh()) return;
    const payload=event ? {calendarId:event.id,...changed()} : values();
    if (!event) for (const key of ['note','location']) if (payload[key]==null) delete payload[key];
    if ('startsLocal' in payload || 'endsLocal' in payload) payload.timezone=zone;
    commit(event?'editCalendar':'createCalendar',payload,save);
  };
  if (remove) remove.onclick=()=>{
    if (!fresh()) return notice(updatedNotice,true);
    if (dirty() || sheetWriting) return;
    const interval=proposalInterval(event.startAt,event.endAt) || event.startAt+' – '+event.endAt;
    openSheet('取消日程',`<div class="panelbody move-day">
      <p><strong>${esc(event.title)}</strong></p>
      <p>${esc(interval)}</p>
      <p>整场日程会从规划中移除，已有待办不变。</p></div>
      <p id="eventMessage" role="alert" hidden></p>
      <div class="panel-actions"><button id="keepEvent">保留日程</button>
      <button id="cancelEvent" class="primary">确认取消日程</button></div>`,'calendar-editor');
    message=$('#eventMessage');
    const yes=$('#cancelEvent');
    $('#keepEvent').onclick=()=>closeSheet(true);
    yes.onclick=()=>commit('cancelCalendar',{calendarId:event.id},yes);
  };
  refresh();
}
