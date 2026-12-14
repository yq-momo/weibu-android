// Reuse business renderers while preserving the historical version in the reply.
// Only explicit choices on the latest offer can submit. Quotes and edits stay as drafts.
function sameTitleGroup(action,raw) {
  if (!action.title || !raw.actions?.some(a=>String(a.id)!==String(action.id) && a.title===action.title))
    return '';
  return actionContext(action,raw.tasks ?? raw.items ?? [],[]).groupTitle;
}

function receiptReference(card) {
  const raw = businessSnapshot?.raw;
  if (!raw) return null;
  const [type,rows] = ({
    item:['group', raw.tasks], action:['action', raw.actions],
    knowledge:['preference',raw.preferences], calendar:['event',raw.schedules],
  })[card.kind] || [];
  const current = rows?.find(x => String(x.id)===card.id);
  if (!current) return null;
  if (card.kind==='knowledge' && card.version && current.version && current.version!==card.version)
    return null;
  const group = card.kind==='action' && sameTitleGroup(current,raw);
  return {type,id:card.id,label:group ? group+' · '+current.title : current.title || card.title};
}

function receiptTime(card) {
  const start = card.start.replace('T',' '), end = card.end.replace('T',' ');
  const differentDay = start.slice(0,10)!==end.slice(0,10);
  return start.slice(11,16)+'–'+(differentDay ? end.slice(0,16) : end.slice(11,16));
}

function receiptKind(card) {
  if (card.state==='deleted') return '已删除';
  if (card.state==='completed') return '已完成';
  if (card.kind==='calendar') return (card.state==='cancelled' ? '已取消 · ' : '日程 · ') +
    card.start.slice(0,10) + (card.zone===businessSnapshot?.raw.timeZone ? '' : ' · '+card.zone);
  if (card.kind==='knowledge') return card.state==='inactive' ? '已停用' :
    [card.method ? '个人方法' : card.validUntil ? '限期记录' : '个人认知',
      card.source && preferenceSource(card)].filter(Boolean).join(' · ');
  if (card.kind==='direction') return card.day + ' · 推进方向';
  if (card.kind==='item') return card.state==='suspended' ? '已暂缓'
      : card.question ? '等待反馈' : '事项';
  return card.day ? card.day + (card.baseline ? ' · 保底' : ' · 进阶') : '待安排';
}

function mindReceiptCard(card, proposed, pickText = '') {
  const node = document.createElement('div');
  node.className='mind-receipt-row';
  const label = document.createElement('div');
  label.className = 'mind-receipt-label';
  const reference = receiptReference(card);
  const sameName = card.kind==='action' && reference && card.subject &&
    businessSnapshot.raw.actions.some(a=>String(a.id)!==String(card.id) && a.title===card.title);
  label.textContent = proposed || (sameName ? card.subject+' · ' : '')+receiptKind(card);
  if (reference) {
    const button = document.createElement('button');
    button.className = 'mind-requote';
    button.textContent = pickText ? '选这条' : '引用修改';
    button.setAttribute('aria-label',pickText ? '选这条 '+taskShort(card.subject,32) : '引用修改 '+taskShort(reference.label,32));
    button.onclick = () => {
      const ref = receiptReference(card);
      if (!ref) return notify('对象已更新，请从当前页面重新引用');
      button.dispatchEvent(new CustomEvent('mind-draft',{bubbles:true,detail:{ref,text:pickText,pick:Boolean(pickText)}}));
    };
    label.append(button);
  }
  node.append(label);
  const details = document.createElement('div');
  if (card.kind==='action') {
    details.innerHTML=taskInfo({id:card.id,title:card.title,criterion:card.criterion,
      groupTitle:card.standalone?'':card.subject,done:card.state==='completed',
      standalone:card.standalone,itemDue:card.standalone?null:card.due,actionDue:card.standalone?card.due:null,
      note:card.note,readOnly:true,min:card.minutes});
    details.querySelector('.plan-card-criterion')?.prepend('完成标准 · ');
    if (card.exampleTime) {
      const clock = document.createElement('p');
      clock.className = 'mind-clock';
      clock.textContent = '建议时段 '+card.exampleTime;
      details.append(clock);
    }
  } else if (card.kind==='calendar') {
    details.className = 'event';
    details.innerHTML=eventInfo({...card,time:receiptTime(card)});
    const note = details.querySelector('.event-detail');
    if (note && card.note.length<=120) note.open = true;
  } else {
    const title = document.createElement('strong');
    title.textContent=card.title;
    details.append(title);
    for (const fact of [card.kind==='knowledge' && preferenceMeta(card),
                       card.subject,card.outcome,card.progress && '最近进展 · '+card.progress,
                       card.progressCleared && '已清除当前进展',card.question,card.due && '截止 '+card.due]) {
      if (!fact || fact===card.title) continue;
      const line=document.createElement('p');
      line.textContent=fact;
      details.append(line);
    }
  }
  node.append(details);
  return node;
}

function acceptedPlanTrail(data) {
  const details=document.createElement('details');
  details.className='mind-follow-up';
  const caption=document.createElement('summary');
  caption.textContent='点选试排后 · '+data.placements+' 项安排'+(data.limited?'（部分记录）':'');
  details.append(caption);
  function row(value) {
    const line=document.createElement('p');
    line.textContent=value;
    details.append(line);
  }
  function day(value) {
    const [year,month,date]=value.slice(0,10).split('-');
    return (year===data.asOf.slice(0,4)?'':year+'年')+Number(month)+'月'+Number(date)+'日';
  }
  function stamp(value) {
    return day(value)+' '+value.slice(11,16);
  }
  const end=data.start.slice(0,10)===data.through.slice(0,10)?data.through.slice(11,16):stamp(data.through);
  row((data.start===data.through?stamp(data.start):stamp(data.start)+' 至 '+end)+' 采纳');
  details.lastChild.className='mind-follow-period';
  const facts=[];
  if (data.checked) facts.push('原安排下勾选 '+data.checked+' 项');
  if (data.moved) facts.push('改期 '+data.moved+' 项'+(data.checkedAfterMove?'，其中 '+data.checkedAfterMove+' 项已勾选':''));
  if (data.withdrawn) facts.push('退出原安排 '+data.withdrawn+' 项');
  if (data.open) facts.push('未见有效勾选 '+data.open+' 项');
  if (data.unresolved) facts.push('后续待核对 '+data.unresolved+' 项');
  if (facts.length) row(facts.join(' · '));
  if (data.placements>data.examples.length) row('以下各举一项');
  for (const sample of data.examples) {
    const label=document.createElement('strong');
    label.textContent=sample.title;
    details.append(label);
    const labelDay=sample.moves?day(sample.day)+' → '+day(sample.lastDay):'原计划 '+day(sample.day);
    const value=sample.state==='原安排下有勾选'?'已勾选':sample.state.replace(/^改期后(?:又)?/,'');
    row(labelDay+' · '+value);
    if (sample.moves>1) row('共改期 '+sample.moves+' 次');
  }
  if (data.asOf!==data.through) row('核对至 '+stamp(data.asOf));
  if (data.withdrawn) row('退回后重新安排的结果分开算。');
  return details;
}

function estimateHistory(history) {
  const detail=document.createElement('details');
  const heading=document.createElement('summary');
  heading.textContent='估时修改经过'+(history.restored?' · '+history.restored+' 项改回录入值':'');
  detail.append(heading);
  const label=n=>n==null?'未填':String(n);
  for (const item of history.examples) {
    const title=document.createElement('strong');
    title.textContent=item.atEntry || '这七天内未查到录入记录';
    const row=document.createElement('p');
    const changes=item.changes;
    const full=changes.length===item.edits;
    const continuous=changes.every((step,i)=>!i || changes[i-1].after===step.before);
    const oneChannel=changes.every(step=>step.via===changes[0].via);
    const trail=continuous && oneChannel ?
      changes[0].via+' · '+[label(changes[0].before),...changes.map(step=>label(step.after))].join(' → '):
      changes.map(step=>step.via+' '+label(step.before)+' → '+label(step.after)).join('，');
    row.textContent=(full?'':'最近 '+changes.length+' 次 · ')+trail+' 分钟'+
      (item.descriptionChanged?'，标题或完成标准也改过。':'');
    detail.append(title,row);
  }
  const note=document.createElement('p');
  note.textContent='按修改顺序列出。估时变过，不代表实际用时变了。'+
    (history.count>history.examples.length?'只列三项示例。':'')+
    (history.limited?'只核对最近 400 条相关记录。':'');
  detail.append(note);
  return detail;
}

function reviewActivity(data) {
  const day = stamp => {
    if (!data.rolling) return stamp;
    const parts = new Intl.DateTimeFormat('zh-CN', {
      timeZone:data.zone,month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23',
    });
    return parts.format(new Date(stamp));
  };
  const aside = document.createElement('aside');
  aside.className = 'mind-activity';
  const header = document.createElement('strong');
  header.textContent = data.actionTitle ? '只看「'+data.actionTitle+'」' :
      data.rolling ? '这七天的协作记录' : '这段时间的全部行动记录';
  const dates = document.createElement('p');
  dates.textContent = day(data.from)+(data.from===data.to ? '' : ' 至 '+day(data.to));
  const grid = document.createElement('dl');
  for (const [label,value] of [['勾选',data.checks],['撤销',data.undos],['仍有效',data.kept]]) {
    const group=document.createElement('div');
    const term=document.createElement('dt'), amount=document.createElement('dd');
    term.textContent=label;
    amount.textContent=value+' 次';
    group.append(term,amount);
    grid.append(group);
  }
  const note=document.createElement('p');
  note.textContent='“仍有效”只算这段时间内勾选、截至回复时未撤销的记录。';
  if (data.actionTitle && data.checks>data.kept && !data.undos)
    note.textContent='这段时间勾选的记录后来有撤销。上面的撤销次数只算这段时间内的操作。';
  const quiet = data.rolling && !data.checks && !data.undos;
  if (quiet) note.textContent='';
  if (data.rolling && data.accepted+data.rejected)
    note.textContent+=[data.accepted && '确认了 '+data.accepted+' 份提案',
                      data.rejected && '拒绝了 '+data.rejected+' 份提案'].filter(Boolean).join('，')+'。';
  aside.append(header,dates);
  if (!quiet) aside.append(grid);
  if (note.textContent) aside.append(note);
  for (const item of data.spokenTimes || []) {
    const detail=document.createElement('details');
    const heading=document.createElement('summary');
    heading.textContent='当时能用的时间和行动估时';
    const note=document.createElement('p');
    note.textContent=item.title+' · 你说还有 '+item.available+' 分钟可用。'+
      (item.explicitEstimate==null?'没查到你另报的明确估时。':'你给这一步的估时是 '+item.explicitEstimate+' 分钟。')+
      (item.recorded==null?'录入时没填估时。':'录入时填了 '+item.recorded+' 分钟。');
    detail.append(heading,note);
    aside.append(detail);
  }
  const audit=data.estimateAudit;
  if (audit?.different) {
    const detail=document.createElement('details');
    const heading=document.createElement('summary');
    heading.textContent='最初有 '+audit.different+' 项估时和原话不同';
    detail.append(heading);
    const minutes=n=>n==null?'未填':n+' 分钟';
    for (const item of audit.examples) {
      const title=document.createElement('strong');
      title.textContent=item.title;
      const row=document.createElement('p');
      row.textContent='你说 '+minutes(item.requested)+'，当时录入 '+minutes(item.recorded)+
        (item.last===item.recorded?'，截至回复时仍有差异。':item.last===item.requested?'，后来已和原话一致。':'，后来改为 '+minutes(item.last)+'。');
      detail.append(title,row);
    }
    const caption=document.createElement('p');
    caption.textContent='只核对这七天里能对应到一件事的估时。'+
      (audit.examples.length<audit.different?'这里只列最近三项。':'')+'这次没改动记录。';
    detail.append(caption);
    aside.append(detail);
  }
  const edits=data.estimateChanges;
  if (edits) {
    const detail=document.createElement('details');
    const heading=document.createElement('summary');
    heading.textContent='录入后手动调整的估时 · '+(edits.longer+edits.shorter)+' 项';
    detail.append(heading);
    for (const example of edits.examples) {
      const row=document.createElement('p');
      row.textContent=example.atEntry+' · '+example.original+' → '+example.adjusted+' 分钟';
      detail.append(row);
    }
    const caption=document.createElement('p');
    caption.textContent='按对话录入时的标题展示，调长 '+edits.longer+' 项，调短 '+edits.shorter+
      ' 项。'+(edits.withOtherEdits?'其中 '+edits.withOtherEdits+' 项还改过标题或完成标准。':'')+
      (audit?.matchesBeforeManual?'其中 '+audit.matchesBeforeManual+' 项最初按你说的时间录入。':'')+
      '每项只算一次，无法据此判断实际用时。'+(edits.limited?'仅核对最近 400 条相关记录。':'');
    detail.append(caption);
    aside.append(detail);
  }
  if (data.estimateHistory) aside.append(estimateHistory(data.estimateHistory));
  if (data.acceptedPlans?.placements) aside.append(acceptedPlanTrail(data.acceptedPlans));
  if (data.dayChoices) {
    const count=data.dayChoices;
    const note=document.createElement('p');
    note.textContent='你确认了 '+count.applied+' 次减量，共退回 '+count.returned+' 组。'+
      (count.adjusted?'其中 '+count.adjusted+' 次，你选了要保留的组。':'');
    aside.append(note);
  }
  if (data.bufferTrials) {
    const note=document.createElement('p');
    note.textContent='试排给过 '+data.bufferTrials.offered+' 次精简选项，你点选并排入了 '+data.bufferTrials.applied+' 次。';
    aside.append(note);
  }
  return aside;
}

function trialOption(message) {
  const data=message.receipt.trial;
  const section=document.createElement('div');
  section.className='mind-trial';
  const reason=document.createElement('p');
  reason.textContent='下次试排，要多一份留余量的选择吗？';
  const detail=document.createElement('p');
  detail.textContent='保留保底和到期行动。确认后试用七天，到期自动停止。';
  const start=offerButton('查看并确认试用',()=>actOnReceipt(start,message,data,'trial',[],data.draft));
  start.className='mind-start-trial';
  section.append(reason,detail,start);
  return section;
}

// These actions are created by the host from one immutable offer. Model
// choices stay editable text. No client-provided command is sent to the writer.
function actOnReceipt(node, message, offer, kind, cards, text, submit=true) {
  if (!text || businessSnapshot?.revision!==offer.revision || businessSnapshot?.today!==offer.asOf ||
      !node.isConnected || chatReadOnly)
    return notify('日期或记录有变化，请重新核对');
  const refs=cards.map(receiptReference);
  if (refs.some(r=>!r)) return notify('对象有变化，请从当前页面重新引用');
  node.dispatchEvent(new CustomEvent('mind-draft',{bubbles:true,detail:{
    text, refs, submit, proposal:{kind,jobId:message.jobId},
  }}));
}

function offerButton(label, handler) {
  const el=document.createElement('button');
  el.type='button';
  el.textContent=label;
  el.onclick=handler;
  return el;
}

function chooseCard(message,card,original) {
  const offer=message.receipt.pickOne;
  if (!offer.allowed?.includes(card.id)) return original;
  const row=document.createElement('div');
  row.className='mind-pick';
  const tap=offerButton('',()=>actOnReceipt(tap,message,offer,'pick',[card],offer.draft));
  tap.className='mind-pick-body';
  const title=document.createElement('strong');
  const facts=document.createElement('span');
  const action=document.createElement('span');
  title.textContent=card.title;
  const when=card.day===offer.asOf?'今天':card.day;
  facts.textContent=[card.subject!==card.title && card.subject,
    when && (when+(card.baseline?' · 保底':'')),
    card.minutes && card.minutes+' 分钟',card.due && '截止 '+card.due.slice(0,10)].filter(Boolean).join(' · ');
  action.className='mind-pick-action';
  action.textContent=offer.label+(offer.confirm.includes(card.id)?' · 需确认':'')+' ›';
  tap.append(title,facts,action);
  row.append(tap);
  // Keep a distinct editable path, e.g. if the date or estimate also changes.
  const edit=original.querySelector('.mind-requote');
  if (edit) {
    edit.textContent='改后再发';
    edit.setAttribute('aria-label',edit.getAttribute('aria-label')+'，先改草稿');
    row.append(edit);
  }
  return row;
}

// History and the business snapshot are read independently. A newer
// suggestion is still arriving. It has never been superseded by this read.
function suggestionState(message, suggestion) {
  if (!message.latest || chatReadOnly) return 'past';
  if (!businessSnapshot || businessSnapshot.revision < suggestion.revision) return 'checking';
  return businessSnapshot.revision===suggestion.revision && businessSnapshot.today===suggestion.asOf
    ? 'ready' : 'past';
}

function suggestionDraft(group, message, state) {
  const receipt=message.receipt, s=receipt.suggestion;
  if (state==='past') return;
  if (state==='checking') {
    const status=document.createElement('p');
    status.className='mind-offer-note';
    status.setAttribute('role','status');
    status.textContent='正在核对最新安排…';
    group.append(status);
    return;
  }
  const edit=offerButton('带到草稿里修改',()=>actOnReceipt(edit,message,s,'suggestion',receipt.cards,s.draft,false));
  edit.className='mind-accept-draft';
  const options=document.createElement('div');
  options.className='mind-options';
  options.setAttribute('role','group');
  options.setAttribute('aria-label','选择怎样安排');
  const all=offerButton(s.confirm?'核对整份安排':receipt.cards.length===1?'安排这一项':'按这个顺序排',
    ()=>actOnReceipt(all,message,s,'suggestion',receipt.cards,s.draft));
  all.className='mind-all';
  options.append(all);
  if (s.lighter) {
    const tag=document.createElement('p');
    tag.className='mind-buffer';
    const n=s.lighter.count;
    tag.textContent='只排前 '+n+' 项，可多留 '+s.lighter.saved+' 分钟，合计还剩 '+s.lighter.free+' 分钟。';
    group.append(tag);
    const label=(s.confirm?'只核对':'只排')+(n===1?'第一项':'前 '+n+' 项');
    const light=offerButton(label,()=>actOnReceipt(light,message,s,'lighter',receipt.cards.slice(0,n),s.lighterDraft));
    light.className='mind-lighter';
    options.append(light);
  }
  if (s.firstDraft && s.lighter?.count!==1) {
    const first=offerButton(s.confirm?'只核对第一项':'只排第一项',
      ()=>actOnReceipt(first,message,s,'first',receipt.cards.slice(0,1),s.firstDraft));
    first.className='mind-first';
    options.append(first);
  }
  if (s.swapDraft) {
    const swap=offerButton(receipt.cards.length===2?'换个顺序':'调换前两项',
      ()=>actOnReceipt(swap,message,s,'swap',receipt.cards,s.swapDraft));
    swap.className='mind-swap';
    options.append(swap);
  }
  group.classList.add('mind-has-options');
  group.append(options,edit);
}

function reliefPreview(info, jobId) {
  const box = document.createElement('section');
  box.className='mind-receipt mind-relief';
  box.setAttribute('aria-label','减量试算');
  const title = document.createElement('div');
  title.className='mind-receipt-header';
  title.textContent=info.day+' · 减量试算';
  const notes = document.createElement('p');
  const budget='剩余可用 '+info.remainingBudget+' 分钟';
  if (info.status==='blocked') {
    notes.textContent=budget+'。已开始或受保护的组就需要 '+info.fixedMinutes+' 分钟，仍差 '
      +info.unavoidableShortfall+' 分钟。';
  } else if (info.status==='unknown') {
    notes.textContent=budget+'，另有 '+info.unknown+' 项未估时。先核实用时。';
  } else {
    notes.textContent=budget+'。下面 '+info.returnWhole.length+' 组如退回待安排，未完成的工作将从 '
      +info.knownOutstanding+' 分钟减到 '+info.keepKnownMinutes+' 分钟。';
  }
  box.append(title,notes);
  const groups = info.returnWhole || info.needEstimate || info.protected || [];
  for (const g of groups) {
    const item = document.createElement('div');
    item.className='mind-relief-group';
    const label = document.createElement('small');
    label.textContent=(g.baseline ? '保底 · ' : '')+(g.unknown ? '用时待核对' : g.knownMinutes+' 分钟');
    const name = document.createElement('strong');
    name.textContent=g.actions.join('、')+(g.count>g.actions.length ? ' 等 '+g.count+' 项' : '');
    item.append(label,name);
    box.append(item);
  }
  if (info.affectsDueToday || info.affectsBaseline) {
    const impact = document.createElement('p');
    impact.textContent=[info.affectsDueToday && '涉及今天或更早截止的行动',
      info.affectsBaseline && '会减少已排保底'].filter(Boolean).join('，')+'。';
    box.append(impact);
  }
  const ids = groups.flatMap(g=>g.actionIds);
  if (info.draft && info.status==='suggestion' && info.canPropose && ids.length<=30 && groups.every(g=>g.count===g.actionIds.length)) {
    const button = document.createElement('button');
    button.type='button';
    button.className='mind-accept-draft';
    button.textContent='按此减量 · 加入草稿';
    button.onclick=()=>{
      const refs=ids.map(id=>receiptReference({kind:'action',id}));
      if (refs.some(r=>!r) || businessSnapshot?.revision!==info.revision || businessSnapshot?.today!==info.asOf)
        return notify('日期或安排有变化，请重新试算');
      box.dispatchEvent(new CustomEvent('mind-draft',{bubbles:true,detail:{
        text:info.draft, refs, proposal:{kind:'relief',jobId},
      }}));
    };
    box.append(button);
  }
  return box;
}

function estimateReference(message) {
  const sample=message.receipt.referenceEstimate;
  const section=document.createElement('section');
  section.className='mind-activity mind-estimate';
  section.setAttribute('aria-label','手动填写的历史估时');
  const name=document.createElement('strong');
  name.textContent=sample.title;
  const scope=document.createElement('p');
  scope.textContent=sample.values.length ? '近 90 天 · 同样的事，你手动填过的估时' : '近 90 天没有查到可对照的手填估时';
  section.append(name,scope);
  if (sample.values.length) {
    const bars=document.createElement('dl');
    sample.values.forEach((value,i)=>{
      const group=document.createElement('div');
      const label=document.createElement('dt');
      const when=document.createElement('time');
      when.dateTime=sample.dates[i];
      when.textContent=sample.dates[i].slice(5).replace('-','/');
      label.append(when);
      const minutes=document.createElement('dd');
      minutes.textContent=value+' 分';
      group.append(label,minutes);
      bars.append(group);
    });
    section.append(bars);
  }
  const basis=document.createElement('details');
  const head=document.createElement('summary');
  head.textContent='这些记录是怎么选的';
  const text=document.createElement('p');
  text.textContent='只看已完成、事项和待办描述一致的记录。每个编辑日只取最后一条，最多看五天。估时无法说明实际花了多久。';
  if (sample.matchedActions)
    text.textContent='这 '+sample.matchedActions+' 条待办的估时集中在 '+sample.editingDays+' 天。'+text.textContent;
  if (sample.rangeMinutes)
    text.textContent+='算上同一天的其他待办，估时范围是 '+sample.rangeMinutes.join(' 至 ')+' 分钟。';
  basis.append(head,text);
  section.append(basis);
  if (message.latest && sample.draft && !chatReadOnly && businessSnapshot?.revision===sample.revision &&
      businessSnapshot?.today===sample.asOf) {
    const label=(sample.confirm?'查看并确认估时 · ':'这次估时用 ')+sample.hint+' 分钟';
    const button=offerButton(label,()=>actOnReceipt(button,message,sample,'estimate',
      [{kind:'action',id:sample.actionId}],sample.draft));
    button.className='mind-estimate-set';
    section.append(button);
  }
  return section;
}

function resultHistory(data) {
  const details=document.createElement('details');
  details.className='mind-activity mind-trail mind-result';
  const head=document.createElement('summary');
  const names={'更新事项进展':'记进展','清除事项进展':'清进展','勾选行动':'勾选','撤销勾选':'撤销'};
  const order=data.savedOrder.map(x=>names[x.event]);
  head.textContent='核对依据 · '+(order.length===2?'先'+order[0]+'，后'+order[1]:data.savedOrder[0].event);
  const list=document.createElement('ol');
  details.append(head,list);
  for (const event of data.savedOrder) {
    const entry=document.createElement('li');
    const label=document.createElement('strong');
    label.textContent=event.via+event.event;
    const time=document.createElement('time');
    time.dateTime=event.at;
    time.textContent=event.at.slice(0,16).replace('T',' ');
    const name=document.createElement('span');
    name.textContent=event.event.includes('进展') ? data.itemTitle : data.actionTitle;
    entry.append(label,time,name);
    list.append(entry);
  }
  const note=document.createElement('p');
  note.textContent='只按保存顺序核对，勾选仅代表行动完成。';
  details.append(note);
  return details;
}

function actionAdjustments(data) {
  const details=document.createElement('details');
  details.className='mind-activity mind-trail';
  const head=document.createElement('summary');
  head.textContent=data.title+' · '+(data.limited?'最近 ':'')+data.rows.length+' 条改动';
  details.append(head);
  for (const change of data.rows) {
    const row=document.createElement('p');
    const label=change.at.slice(0,16).replace('T',' ')+' · '+change.via;
    const value=n=>n==null?'未设置':change.field==='minutes'?n+' 分钟':String(n);
    const record=(change.field==='minutes'?'估时':'计划日')+'　'+value(change.before)+' → '+value(change.after);
    row.append(document.createTextNode(label),document.createElement('br'),document.createTextNode(record));
    details.append(row);
  }
  const limit=document.createElement('p');
  limit.textContent='按修改时间核对 '+data.from+(data.from===data.to?'':' 至 '+data.to)+
    ' 的估时和改期。'+(data.limited?'这里只显示最近 12 条。':'')+'估时不能代表实际用时。';
  details.append(limit);
  return details;
}

function showPlanChanges(data) {
  const section = document.createElement('section');
  section.className = 'mind-receipt mind-adjustments';
  const heading = document.createElement('div');
  heading.className = 'mind-receipt-header';
  heading.textContent = '调整记录 · '+data.from+(data.from===data.to ? '' : ' 至 '+data.to);
  section.append(heading);
  const more = document.createElement('details'), toggle=document.createElement('summary');
  toggle.textContent='其余 '+(data.steps.length-3)+' 条调整';
  more.append(toggle);
  data.steps.forEach((step,i)=>{
    const row=document.createElement('div'), title=document.createElement('strong');
    row.className='mind-receipt-row';
    title.textContent=step.nameAtChange;
    const label=document.createElement('div');
    label.className='mind-receipt-label';
    label.textContent=step.at.slice(0,16).replace('T',' ')+' · '+step.kind+(step.toDay ? '至 '+step.toDay : '');
    const detail=document.createElement('p');
    detail.textContent='原排在 '+step.fromDay+
      (step.nameAtChange!==step.currentName ? ' · 后来改名为“'+step.currentName+'”' : '');
    row.append(label,title,detail);
    (i<3 ? section : more).append(row);
  });
  if (data.steps.length>3) section.append(more);
  if (data.more) {
    const note=document.createElement('p');
    note.textContent='这里只显示部分变更。缩短日期范围可以看得更全。';
    section.append(note);
  }
  return section;
}

function answerText(text) {
  // One inline emphasis convention. Always insert text, never HTML.
  const fragment=document.createDocumentFragment();
  const strong=/(^|[^*])\*\*([^\s*](?:[^\n*]{0,58}[^\s*])?)\*\*(?!\*)/gu;
  let start=0;
  for (const hit of text.matchAll(strong)) {
    fragment.append(text.slice(start,hit.index)+hit[1]);
    const mark=document.createElement('strong');
    mark.textContent=hit[2];
    fragment.append(mark);
    start=hit.index+hit[0].length;
  }
  fragment.append(text.slice(start));
  return fragment;
}

function mindAnswer(reply, text, compact) {
  // Keep at least one complete thought, never split graphemes or hide a card,
  // confirmation, refusal or a question the user still needs to answer.
  if (compact && text.length>100 && !/(?:无法|尚未|风险|禁止|注意|紧急|需[要你]确认|[？?]\s*$)/.test(text)) {
    const end = text.search(/[。！](?:[”」』])?(?=\s*[^。！])/);
    if (end>=7 && end<95 && text.length-end>32) {
      const split = end+(/[”」』]/.test(text[end+1]) ? 2 : 1);
      const extra = document.createElement('details'), toggle=document.createElement('summary');
      extra.className='mind-more-text';
      toggle.textContent='展开完整回复';
      extra.ontoggle=() => { toggle.textContent=extra.open?'收起补充内容':'展开完整回复'; };
      extra.append(toggle,answerText(text.slice(split).trimStart()));
      reply.append(answerText(text.slice(0,split)),extra);
      return;
    }
  }
  const end = text.search(/[。！？](?:[”」』])?(?=\s*[^。！？])/);
  if (text.length>=42 && end>=5 && end<=55 && text.length-end>10 &&
      !/^(?:[-*#]|\d+[.、])/.test(text) && !text.slice(0,end).includes('\n')) {
    const split = end+(/[”」』]/.test(text[end+1]) ? 2 : 1);
    const lead=document.createElement('span');
    lead.className='mind-lead';
    lead.append(answerText(text.slice(0,split)));
    reply.append(lead,answerText(text.slice(split).trimStart()));
  } else reply.append(answerText(text));
}

function renderMindReply(reply, message) {
  const receipt = message.receipt || {};
  const body = message.reply || '';
  const suffix = /\n（(?:系统回执：)?本次未修改业务数据。）$/;
  const noWrite = suffix.test(body);
  const text = body.replace(suffix,'').trim();
  const style = mindControls()?.assistant;
  // Keep the original wording accessible after approval, without asking
  // for consent a second time. Never infer a successful write from the prose.
  const prior = receipt.changes?.length && receipt.cards?.length && message.appliedKinds?.length &&
    /^(?:请(?:你)?确认|等你确认|需要你确认|确认后|你确认后)|(?:确认后|确认再)(?:再|才|我|就|会|执行|保存|写入)/.test(text);
  if (!prior && ((!receipt.cardAnswer && text !== '变更详情见下方。') || !receipt.cards?.length))
    mindAnswer(reply,text,noWrite && style?.voice==='brief' && style.effort!=='classic' && !Object.keys(receipt).length);
  if (receipt.cards?.length) {
    const group = document.createElement('section');
    group.className='mind-receipt';
    const proposal = receipt.suggestion;
    const phase = proposal && suggestionState(message,proposal);
    const pick = message.latest && !chatReadOnly && receipt.pickOne && receipt.pickOne.revision===businessSnapshot?.revision &&
      receipt.pickOne.asOf===businessSnapshot?.today && message.text;
    group.setAttribute('aria-label',proposal ? '试排建议' : receipt.view ? '查询结果' : '本次操作回执');
    const header = document.createElement('div');
    header.className = 'mind-receipt-header';
    const name = receipt.changes?.includes('deleteItem') || receipt.changes?.includes('deleteAction')
      ? '删除记录' : receipt.changes?.includes('schedule') ? '已安排' : '已保存';
    header.textContent = proposal ? (proposal.days ? '多日试排' : '试排 '+proposal.day)+
      (phase==='past' ? ' · 当时的建议' : ' · 尚未安排')
      : pick ? (receipt.pickOne.draft ? (receipt.pickOne.day ? '点卡片移到 '+receipt.pickOne.day : '点卡片'+receipt.pickOne.label)
                  : '选中后带回原话，再发送') : receipt.view ? '查询时的记录' : name+' · 当时的记录';
    group.append(header);
    const remaining = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent='其余 '+(receipt.cards.length-3)+' 条记录';
    remaining.append(summary);
    const sequence = proposal?.days?.flatMap(row=>Array.from({length:row.count},(_,i)=>
      row.day + ' · ' + (i<row.baseline?'建议保底':'建议进阶')));
    receipt.cards.forEach((card,index) => {
      const label = sequence ? sequence[index] : proposal
        ? (index < proposal.baseline ? '建议保底' : '建议进阶') : null;
      // Keep a proposed change visible in full before offering a draft.
      const row=mindReceiptCard(card,pick ? card.subject : label,pick || '');
      (index<3 || proposal || pick ? group : remaining).append(
        pick && receipt.pickOne.draft ? chooseCard(message,card,row) : row);
    });
    if (!proposal && !pick && receipt.cards.length>3) group.append(remaining);
    const facts = [...(receipt.facts || [])];
    if (receipt.cards.some(c=>c.exampleTime))
      facts.push(proposal ? '采纳时只排到这一天，时刻供参考' : '按天保存，未新建日程');
    if (receipt.total>receipt.cards.length) facts.push(`共 ${receipt.total} 条，更多请查看业务页面`);
    if (facts.length) {
      const foot = document.createElement('p');
      foot.textContent=facts.filter(Boolean).join('。');
      group.append(foot);
    }
    if (prior) {
      const details = document.createElement('details');
      const label = document.createElement('summary');
      label.textContent = '确认前的说明';
      details.append(label,answerText(text));
      group.append(details);
    }
    const dateChoice = receipt.dateChoice;
    if (dateChoice && message.latest && !chatReadOnly && dateChoice.draft &&
        dateChoice.revision===businessSnapshot?.revision && dateChoice.asOf===businessSnapshot?.today &&
        receipt.cards.length===1 && receipt.cards[0].id===dateChoice.actionId && !receipt.cards[0].due) {
      const options = document.createElement('div');
      options.className='mind-options';
      const [year,month,day]=dateChoice.day.split('-');
      const date=(year===dateChoice.asOf.slice(0,4) ? '' : year+' 年 ')+Number(month)+' 月 '+Number(day)+' 日';
      const label=(dateChoice.confirm ? '提议设为 ' : '设为 ')+date+' 截止';
      const button=offerButton(label,()=>actOnReceipt(button,message,dateChoice,'deadline',
        receipt.cards,dateChoice.draft));
      button.className='mind-date-choice';
      options.append(button);
      group.append(options);
    }
    if (receipt.methods?.length) {
      const explanation = document.createElement('details');
      explanation.className = 'mind-methods';
      const heading = document.createElement('summary');
      heading.textContent = '拆解时引用的做法 · '+
        [...new Set(receipt.methods.map(m=>preferenceScope(m.scope)))].join('、');
      explanation.ontoggle = () => {
        const host = explanation.closest('#messages');
        if (!host || !explanation.open) return;
        const area = host.getBoundingClientRect(), box = explanation.getBoundingClientRect();
        const hidden = Math.min(box.bottom-area.bottom+8,box.top-area.top-8);
        if (hidden>0) host.scrollTop+=hidden;
      };
      explanation.append(heading);
      for (const method of receipt.methods) explanation.append(mindReceiptCard(method));
      group.append(explanation);
    }
    if (proposal?.draft) suggestionDraft(group,message,phase);
    reply.append(group);
  }
  if (receipt.planChanges?.steps?.length) reply.append(showPlanChanges(receipt.planChanges));
  if (receipt.acceptedPlans?.placements) {
    const evidence=document.createElement('aside');
    evidence.className='mind-activity';
    evidence.append(acceptedPlanTrail(receipt.acceptedPlans));
    reply.append(evidence);
  }
  if (receipt.review) reply.append(reviewActivity(receipt.review));
  if (receipt.resultCheck?.savedOrder?.length) reply.append(resultHistory(receipt.resultCheck));
  if (receipt.referenceEstimate) reply.append(estimateReference(message));
  if (receipt.adjustments) reply.append(actionAdjustments(receipt.adjustments));
  if (receipt.trial && message.latest && !chatReadOnly && businessSnapshot?.revision===receipt.trial.revision &&
      businessSnapshot?.today===receipt.trial.asOf) reply.append(trialOption(message));
  if (receipt.relief) reply.append(reliefPreview(receipt.relief,message.jobId));
  if (noWrite && !receipt.suggestion && !receipt.pickOne && !receipt.review) {
    const status=document.createElement('small');
    status.className='mind-zero no-change';
    status.textContent='未改动记录';
    status.setAttribute('aria-label','本次未修改业务数据');
    reply.append(status);
  }
  if (receipt.choices?.length && !receipt.suggestion && !receipt.pickOne) {
    const choices = document.createElement('div');
    choices.className='mind-choices';
    choices.setAttribute('role','group');
    choices.setAttribute('aria-label','选一项加入草稿');
    for (const option of receipt.choices) {
      const button = document.createElement('button');
      button.textContent=option;
      button.onclick=() => button.dispatchEvent(new CustomEvent('mind-draft',
        {bubbles:true,detail:{text:option}}));
      choices.append(button);
    }
    reply.append(choices);
  }
}
