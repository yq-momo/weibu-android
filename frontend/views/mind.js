// These three controls are explicit user actions. Chat and planning can read them only.
const mindLevels = {light:'轻快', adaptive:'适中', deep:'深入', classic:'兼容模式'};
const mindVoices = {brief:'简短', natural:'自然', warm:'体贴', detail:'详细'};
const mindControls = () => businessSnapshot?.raw?.mind;
function mindSettingsRows() {
  const profile = mindControls()?.assistant;
  if (!profile) return [];
  const rows=[['assistant', 'ai', '对话偏好', profile.effort === 'classic' ? '兼容模式'
    : mindLevels[profile.effort] + ' · ' + mindVoices[profile.voice], mindPreferences]];
  if (mindControls().trial) rows.push(['trial','ai','试排多留余量','试用中',manageBufferTrial]);
  return rows;
}

function manageBufferTrial() {
  const trial=mindControls()?.trial, revision=businessSnapshot.revision;
  if (!trial) return settings();
  settingsPanel('试排多留余量',`
    <div class="mind-example">
      <span>七天试用</span>
      <p>有明确用时和可用时间时，单日试排会多给一个精简选项，保留保底和到期行动。是否采用由你决定。</p>
      <p>${esc(preferenceEnd(trial.until))}</p>
      <p>可以随时停止。已经安排好的任务会保留。</p>
    </div><p role="alert" id="mindError" hidden></p>`);
  const stop=$('#saveSetting');
  stop.textContent='停止试用';
  stop.onclick=()=>commitMindControl(stop,revision,'retireKnowledge',{knowledgeId:trial.id});
}

function mindDayInfo(offset) {
  const day = dateKey(offset);
  const setting = mindControls()?.days?.find(x => x.day === day);
  const actions = planTasks(offset);
  const groups = [...new Set(actions.map(t => t.unit).filter(Boolean))];
  const baseline = businessSnapshot.raw.plans?.find(p => p.date === day)?.baselineActionIds ?? [];
  const base = new Set(actions.filter(t => baseline.includes(t.id)).map(t => t.unit)).size;
  const total = actions.reduce((sum,t) => sum + (t.min ?? 0),0);
  const unknown = actions.filter(t => t.min == null).length;
  const cap = setting?.capacityMinutes ?? null;
  const floor = setting?.floorCount ?? null;
  return {day, cap, floor, base, groups:groups.length, total, unknown};
}

function mindDayRow(offset) {
  if (offset < 0 || offset > 6 || !mindControls()?.assistant) return '';
  const {cap, floor, base, groups, total, unknown} = mindDayInfo(offset);
  const pressure=mindControls().pressure?.[dateKey(offset)];
  const label = [floor != null ? `目标 ${floor} 组` : base && page==='today' ? `目标 ${base} 组` : '时间与目标'];
  if (cap != null) label.push(`可用 ${cap} 分钟`);
  else if (total && !unknown) label.push(`预计 ${total} 分钟`);
  if (unknown && cap==null) label.push(`${unknown} 项待估时`);
  let note = '';
  if (cap != null && total > cap) note = `已排估时超出 ${total-cap} 分钟`;
  else if (floor != null && base < floor && groups === base)
    note = `还可补 ${floor-base} 组基本行动`;
  else if (floor != null && base < floor) note = '当前基本行动与目标不同';
  const meeting = page==='plan' && window.weibuDataAdapter?.commands?.includes('createCalendar') &&
    businessSnapshot?.raw?.timeZone;
  const add = offset===0 && page==='today' && window.weibuDataAdapter?.commands?.includes('mindControls');
  return `<div class="mind-day">
    <div class="mind-day-top">
    <button type="button" class="mind-goal" data-mind-goal="${offset}">
      <span>${esc(label.join(' · '))}</span>${icon('edit',15)}
    </button>
    ${meeting ? `<button type="button" class="mind-quick" data-new-event="${offset}"><span aria-hidden="true">＋</span><span>记日程</span></button>` : ''}
    ${add ? '<button type="button" class="mind-quick" data-quick-task><span aria-hidden="true">＋</span><span>记待办</span></button>' : ''}
    </div>
    ${note ? `<button class="mind-notice" data-mind-help="${offset}">
      <span>${esc(note)}</span>${pressure?'看减量方案':'商量一下'}${icon('right',15)}</button>` : ''}
    </div>`;
}

// Ask the local journal only when someone actually opens this task. No
// proposal on the list, no model call, no automatic change to the estimate.
async function offerPastEstimate(details) {
  const edit = details.querySelector('[data-detail-edit][data-unestimated]');
  const adapter = window.weibuDataAdapter;
  if (!edit || !adapter?.estimateReference || !adapter.commands?.includes('mindControls') ||
      !mindControls() || mindControls().assistant?.effort==='classic' || details.dataset.checking) return;
  const {revision, today:day}=businessSnapshot, actionId=edit.dataset.detailEdit;
  const current = () => details.isConnected && details.open && !selection && !activeDialog &&
    adapter===window.weibuDataAdapter && revision===businessSnapshot?.revision && day===businessSnapshot?.today;
  details.dataset.checking='1';
  let ref;
  try {
    ref = await adapter.estimateReference({actionId,day,expectedRevision:revision});
  } catch { return; } // The normal editor stays available offline.
  finally { delete details.dataset.checking; }
  if (!current() || !ref || !Number.isSafeInteger(ref.minutes) || ref.minutes<1 ||
      !Array.isArray(ref.values) || !ref.values.includes(ref.minutes) ||
      !ref.values.every(n=>Number.isSafeInteger(n)&&n>0) || ref.values.length<3 || ref.values.length>5) return;
  const row=document.createElement('div'), text=document.createElement('p'), use=document.createElement('button');
  row.className='mind-past-estimate';
  text.textContent='同样的事 · 近 90 天手填估时';
  text.title='只看已完成的待办，每天取最后一次，最多五天。';
  const numbers=document.createElement('strong');
  numbers.textContent=ref.values.join('、')+' 分钟';
  use.type='button';
  use.textContent='填入 '+ref.minutes+' 分钟';
  use.onclick=async () => {
    if (businessBusy || !current()) return;
    use.disabled=true;
    try {
      await commandBusiness('mindControls',{kind:'useEstimate',value:{actionId,day,minutes:ref.minutes}});
      renderUpdates();
      notify('已填入预计用时 '+ref.minutes+' 分钟');
    } catch (e) {
      use.disabled=false;
      notify(e.message || '请重新查看待办');
    }
  };
  row.append(text,numbers,use);
  details.querySelector('.task-detail-body').append(row);
  if (current()) revealTaskDetails(details);
}

function bindMindDay() {
  const quick=$('[data-quick-task]');
  if (quick) quick.onclick = () => {
    if (!selection && !businessBusy && !activeDialog) openNewTask();
  };
  // Retrieve a reference estimate only while that card is open.
  document.querySelectorAll('main .plan-card-extra').forEach(d => {
    d.ontoggle = () => {
      d.querySelector('.mind-past-estimate')?.remove();
      if (!d.open || !d.isConnected || activeDialog || selection) return;
      offerPastEstimate(d);
      // Keep the existing scroll and double-tap timing.
    };
  });
  document.querySelectorAll('[data-mind-progress]').forEach(el => el.onclick = () => {
    if (!selection) mindProgressEditor(el.dataset.mindProgress);
  });
  document.querySelectorAll('[data-mind-goal]').forEach(el => el.onclick = () => {
    if (!selection) mindDayEditor(+el.dataset.mindGoal);
  });
  document.querySelectorAll('[data-mind-help]').forEach(el => el.onclick = () => {
    if (selection) return;
    const n = +el.dataset.mindHelp;
    const view=mindControls()?.pressure?.[dateKey(n)];
    if (view) mindSmallerDay(n,view);
    else discussMindDay(n);
  });
}

function discussMindDay(n) {
  const prompt = `帮我看看 ${dateKey(n)} 的安排能怎么调整。先给建议，不要改动。`;
  openChat([{type:'date',id:'day:'+dateKey(n),date:dateKey(n),label:dateLabel(n)}],
    prompt,{type:'discuss',kind:'day'});
}

// Alternatives were solved against the same dated snapshot. Toggling a pin
// is local to this sheet. The server recomputes the entire choice on commit.
function mindSmallerDay(n, view) {
  const revision=businessSnapshot.revision;
  const pin=[];
  const when=n===0?'今天':dateLabel(n);
  settingsPanel(when+'怎么减量',`
    <div class="mind-balance">
      <div id="mindVariant" aria-live="polite"></div>
      <p id="mindError" role="alert" hidden></p>
      <button type="button" id="mindDiscussDay">和微步商量别的安排${icon('right',15)}</button>
    </div>`);
  const save=$('#saveSetting'), body=$('#mindVariant');
  $('#back').textContent='先不改';
  $('#back').onclick=()=>closeSheet(true);
  $('#mindDiscussDay').onclick=()=>{
    closeSheet(true);
    discussMindDay(n);
  };
  const allowed=(set)=>view.choices.find(ids=>ids.every(id=>!set.includes(id)));
  function show() {
    const ids=allowed(pin);
    const chosen=view.groups.filter(g=>ids.includes(g.id));
    const deferred=chosen.reduce((sum,g)=>sum+g.minutes,0);
    const left=view.planned-deferred;
    const risk=[chosen.some(g=>g.due)&&'包含当天或更早截止的行动',
      chosen.some(g=>g.baseline)&&'已排保底会减少，目标不变'].filter(Boolean);
    const keep=view.groups.filter(g=>!ids.includes(g.id));
    const label=g=>[g.baseline&&'保底',g.due&&'到期',g.fixed&&'安排不动',g.minutes+' 分钟'].filter(Boolean).join(' · ');
    const title=g=>g.titles.map(t=>esc(t)).join('、');
    const reason=keep.some(g=>g.due)&&!chosen.some(g=>g.due)?'优先留住到期的行动。':
      keep.some(g=>g.baseline)&&!chosen.some(g=>g.baseline)?'先留住保底。':'其余安排顺序不变。';
    body.innerHTML=`
      <div class="mind-budget"><span>已排估时</span><strong>${view.planned} → ${left} 分钟</strong></div>
      <p id="mindBalanceReason">${when==='今天'?'今天':'当天'}可用 ${view.capacity} 分钟。${reason}${left<view.capacity?'还能留出 '+(view.capacity-left)+' 分钟。':''}</p>
      <h3>退回待安排</h3>
      ${chosen.map(g=>`<div class="mind-back-row">
        <div><small>第 ${g.position} 组 · ${label(g)}</small><strong>${title(g)}</strong></div>
        ${allowed([...pin,g.id])?`<button type="button" data-stay="${view.groups.indexOf(g)}" aria-label="保留第 ${g.position} 组，重新试算">保留这组</button>`:''}
        </div>`).join('')}
      <p class="${risk.length?'mind-risk':''}">${risk.length?risk.join('。')+'。':''}只撤下这次安排，待办仍保留。</p>
      ${keep.length?`<div class="mind-keep"><h3>照原安排做</h3>
        ${keep.map(g=>`<div><span>${pin.includes(g.id)?'已选保留 · ':''}${title(g)}</span><small>${label(g)}</small></div>`).join('')}
      </div>`:''}
      ${pin.length?'<button type="button" id="mindUnpin">恢复最初的建议</button>':''}`;
    save.textContent='确认退回 '+ids.length+' 组';
    save.onclick=()=>commitMindControl(save,revision,'reduceDay',
      {day:view.day,asOf:view.asOf,pin:pin.slice(),returnUnits:ids.slice()});
    function refresh(){
      show();
      body.querySelector('h3').tabIndex=-1;
      body.querySelector('h3').focus({preventScroll:true});
      body.closest('.panelbody').scrollTop=0;
    }
    body.querySelectorAll('[data-stay]').forEach(button=>button.onclick=()=>{
      if (businessBusy) return;
      pin.push(view.groups[+button.dataset.stay].id);
      refresh();
    });
    const reset=$('#mindUnpin');
    if (reset) reset.onclick=()=>{
      if (businessBusy) return;
      pin.length=0;
      refresh();
    };
  }
  show();
}

async function commitMindControl(button, revision, kind, value) {
  if (businessBusy) return;
  const unlock = lockSheet(button);
  try {
    if (businessSnapshot.revision !== revision) throw Error('计划或设置已更新，请重新打开后再保存。');
    if (kind === 'retireKnowledge') await commandBusiness(kind,value);
    else if (kind === 'progress') await commandBusiness('editItem',value);
    else await commandBusiness('mindControls', {kind, value});
    closeSheet(true);
    render();
    notify(kind === 'reduceDay' ? '已退回待安排，待办还在' : kind === 'retireKnowledge' ? '已停止试用，原计划保留' : kind === 'day' ? '已保存当天目标' : kind === 'progress'
      ? (value.progress ? '进展已保存到事项' : '已清除当前进展') : '对话偏好已保存');
  } catch (e) {
    unlock();
    const error = $('#mindError');
    error.hidden = false;
    error.textContent = e.message || '保存未完成，请核对后再试';
    error.scrollIntoView({block:'nearest'});
  }
}

// A tap is evidence of completion only. Leave one optional action after a
// confirmed tap on the final step, without interrupting the next check.
function offerMindResult(task, mark) {
  if (!task.progressTarget || task.done || !mindControls() || mindControls().assistant?.effort==='classic') return;
  const n = businessSnapshot.raw.nextDecisions?.items?.find(x=>x.id===task.progressTarget);
  const info = mark.closest('.task')?.querySelector('.task-info');
  if (!info || !n || (!n.question && (!n.outcome || n.outcome===task.title))) return;
  const button = document.createElement('button');
  button.type='button';
  button.className='task-edit-detail mind-report';
  button.innerHTML=icon('edit',16);
  button.append(document.createTextNode(n.progress?'更新结果':'记下结果'));
  button.onclick=() => {
    if (!selection && !businessBusy && !activeDialog) mindProgressEditor(n.id);
  };
  info.append(button);
}

function mindProgressEditor(itemId) {
  const item = businessSnapshot.raw.tasks.find(x=>x.id===itemId);
  if (!item || !['active','suspended'].includes(item.status)) return notify('请重新查看这个事项');
  const revision = businessSnapshot.revision;
  const initial = item.progress ?? '';
  const decision=businessSnapshot.raw.nextDecisions?.items?.find(t=>t.id===itemId);
  const context=decision?.question || (decision?.outcome && decision.outcome!==item.title ? '目标是'+decision.outcome : '');
  settingsPanel('事项进展',`<div class="edit-field">
    <label for="progressText">${esc(item.title)}</label>
    ${context?`<p class="mind-progress-goal">${esc(context)}</p>`:''}
    <textarea id="progressText" rows="5" placeholder="实际做到了哪一步？还有什么在等结果？"
      aria-describedby="progressHelp"></textarea>
    <p id="progressHelp">下次推进这个事项时会参考这里的记录。保存不会勾选行动或改变长期偏好。</p>
    <p id="progressCount" aria-live="polite"></p>
    <p role="alert" id="mindError" hidden></p></div>`);
  $('#back').onclick = () => closeSheet(true);
  const input = $('#progressText'),save = $('#saveSetting');
  input.value = initial;
  const dirty = () => input.value.trim() !== initial;
  const changed = watchSetting(dirty);
  const refresh = () => {
    const count = Array.from(input.value.trim()).length;
    $('#progressCount').textContent = !count && initial
      ? '保存后会清除当前进展，历史记录仍保留。' : count+' / 500';
    save.disabled = count>500 || !dirty();
    changed();
  };
  input.oninput = refresh;
  save.onclick = () => commitMindControl(save,revision,'progress',{itemId,progress:input.value.trim()||null});
  refresh();
}

function mindDayEditor(offset) {
  const {day, cap, floor, base, groups, total, unknown} = mindDayInfo(offset);
  const revision = businessSnapshot.revision;
  const minutes = [total ? `已估时 ${total} 分钟` : '', unknown ? `${unknown} 项待估时` : ''].filter(Boolean);
  const saved = `已排 ${groups} 组，保底 ${base} 组` + (minutes.length ? '。' + minutes.join('，') : '');
  let count = floor;
  settingsPanel((offset===0 ? '今天' : dateLabel(offset)) + '的目标',`
    <div class="edit-field">
      <label id="floorLabel">基本目标（保底行动量）</label>
      <div class="mind-stepper" role="group" aria-labelledby="floorLabel">
        <button id="floorMinus" aria-label="少一组"><svg width="18" height="18" viewBox="0 0 20 20" aria-hidden="true"><path d="M3 10h14" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>
        <output id="floorValue" aria-live="polite"></output>
        <button id="floorPlus" aria-label="多一组"><svg width="18" height="18" viewBox="0 0 20 20" aria-hidden="true"><path d="M3 10h14M10 3v14" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>
        <button id="floorAuto" aria-pressed="${floor == null}">自动</button>
      </div>
      <p>基本目标按整组计算，最多 8 组。选自动会保留当前分界，之后由微步建议。</p>
    </div>
    <div class="edit-field">
      <label for="mindMinutes">能留给行动的时间 <small>分钟</small></label>
      <input id="mindMinutes" inputmode="numeric" pattern="[0-9]*" maxlength="4"
        value="${cap ?? ''}" autocomplete="off" placeholder="不设上限" aria-describedby="capacityHelp">
      <p id="capacityHelp">扣除日程后，这一天愿意拿出多少分钟？留空不限制，填 0 则微步不再追加。</p>
    </div>
    <div class="mind-summary">
      <p>${esc(saved)}</p>
      <p id="mindImpact" role="status"></p>
    </div>
    <p role="alert" id="mindError" hidden></p>`);
  const save = $('#saveSetting'), input = $('#mindMinutes'), auto = $('#floorAuto');
  $('#back').onclick = () => closeSheet(true);
  const dirty = () => count !== floor || input.value !== String(cap ?? '');
  const changed = watchSetting(dirty);
  const refresh = () => {
    $('#mindError').hidden = true;
    const current = count ?? base;
    $('#floorValue').textContent = count == null ? '当前 '+base+' 组' : count+' 组';
    $('#floorMinus').disabled = current<=0 && count != null;
    $('#floorPlus').disabled = current>=8 && count != null;
    auto.setAttribute('aria-pressed',String(count == null));
    const limit = input.value === '' ? null : Number(input.value);
    const valid = !input.value || (/^\d{1,4}$/.test(input.value) && limit<=1440);
    input.setAttribute('aria-invalid',String(!valid));
    const impact = [];
    if (!valid) impact.push('请输入 0 到 1440 的整数，或留空');
    else if (limit != null && total>limit) impact.push(`超出 ${total-limit} 分钟，已有安排不会自动移走`);
    if (count != null && count>groups) impact.push(`还可补 ${count-groups} 组，保存不会新建待办`);
    if (count != null && count!==floor && Math.min(count,groups)!==base)
      impact.push(`前 ${Math.min(count,groups)} 组作为保底，顺序不变`);
    $('#mindImpact').textContent = impact.join('。');
    save.disabled = !valid || !dirty();
    changed();
  };
  for (const [control,delta] of [['#floorMinus',-1],['#floorPlus',1]]) {
    $(control).onclick = () => { count=Math.max(0,Math.min(8,(count ?? base)+delta)); refresh(); };
  }
  auto.onclick = () => { count=count == null ? base : null; refresh(); };
  input.oninput = refresh;
  save.onclick = () => commitMindControl(save,revision,'day',{
    day, capacityMinutes:input.value === '' ? null : Number(input.value), floorCount:count,
  });
  refresh();
}

function mindPreferences() {
  const initial = mindControls().assistant, revision = businessSnapshot.revision;
  const selection = {...initial};
  const options = (name,caption,values) => `<div class="edit-field">
    <label id="${name}Label">${caption}</label>
    <div class="strength-options" role="group" aria-labelledby="${name}Label">
      ${Object.entries(values).map(([key,label]) =>
        `<button data-pref="${name}" data-value="${key}">${label}</button>`).join('')}
    </div><p id="${name}Hint"></p></div>`;
  settingsPanel('对话偏好',`
    ${options('effort','思考强度',{light:'轻快',adaptive:'适中',deep:'深入'})}
    ${options('voice','回复方式',mindVoices)}
    <div class="mind-example" aria-live="polite">
      <span>示例 · 今天有点累，先做哪件？</span>
      <p id="voiceExample"></p>
    </div>
    <button type="button" id="mindStudy" class="mind-study">试选喜欢的回应<span>可选反馈 ${icon('right',16)}</span></button>
    <details class="mind-compat"><summary>兼容选项</summary>
      <label><input type="checkbox" id="classic"> 使用旧版对话工具</label>
      <p>仅在模型无法使用新版工具时开启。开启后将沿用旧版思考与回复方式，关闭后默认使用适中强度。</p>
    </details>
    <p role="alert" id="mindError" hidden></p>`);
  const classic = $('#classic'), save = $('#saveSetting');
  classic.checked = initial.effort === 'classic';
  classic.parentElement.parentElement.open = classic.checked;
  const dirty = () => selection.effort !== initial.effort || selection.voice !== initial.voice;
  const changed = watchSetting(dirty);
  const study = $('#mindStudy');
  study.onclick = openPreferenceStudy;
  const buttons = document.querySelectorAll('[data-pref]');
  const refresh = () => {
    for (const button of buttons) {
      button.disabled = classic.checked;
      button.setAttribute('aria-pressed',String(selection[button.dataset.pref]===button.dataset.value));
    }
    $('#effortHint').textContent = {
      light:'先给出最直接的帮助，必要时再查资料。',
      adaptive:'简单的事直接处理。遇到取舍，会多核对计划和相关记录。',
      deep:'多比较几种做法并检查风险。可能需要更多时间和模型用量。',
      classic:'当前沿用旧版工具。',
    }[selection.effort];
    $('#voiceHint').textContent = {
      brief:'先说结论和下一步。较长的普通回复可以展开阅读。',
      natural:'像日常交流一样，必要时告诉你取舍的理由。',
      warm:'多照顾当下感受，少一点催促。需要取舍时，先帮你减负。',
      detail:'先给结论，再解释依据、取舍和下一步。',
    }[selection.voice];
    $('#voiceExample').textContent = {
      brief:'先看今天到期的展签。照片可以等等。',
      natural:'照片后天才要，先放一放。展签今天到期，先对一遍名字就好。',
      warm:'今天已经够累了，照片那边先放下吧。展签今天要交，咱们先把最容易出错的名字看一遍，累了就停。',
      detail:'展签今天交，优先核对人名和日期。照片后天才要，今晚可以先搁着，少切换一次。',
    }[selection.voice];
    $('#voiceExample').parentElement.hidden = classic.checked;
    save.disabled = !dirty();
    study.disabled = dirty();
    study.title = dirty() ? '请先保存或取消改动' : '';
    changed();
  };
  buttons.forEach(button => button.onclick = () => {
    selection[button.dataset.pref]=button.dataset.value;
    refresh();
  });
  let previous = initial.effort === 'classic' ? 'adaptive' : initial.effort;
  classic.onchange = () => {
    if (classic.checked) previous=selection.effort;
    selection.effort = classic.checked ? 'classic' : previous;
    refresh();
  };
  save.onclick = () => commitMindControl(save,revision,'assistant',selection);
  refresh();
}

function openPreferenceStudy() {
  openSheet('选择喜欢的回应', '<section class="study" aria-label="微步偏好评测"></section>', 'settings');
  const saveFile = !window.WeibuFiles?.saveFeedback ? null : (name, data, status, button) => {
    if (pendingFeedbackExport) return notify('已有导出正在处理');
    button.disabled = true;
    pendingFeedbackExport = {status,button};
    try {
      status.textContent = '请选择文件保存位置。';
      window.WeibuFiles.saveFeedback(name,data);
    } catch (e) {
      pendingFeedbackExport = null;
      button.disabled = false;
      throw e;
    }
  };
  mountPreferenceStudy($('#sheet .study'),preferenceStudy,{embedded:true,saveFile});
}
