// Used by the offline HTML and the optional study in Settings. Nothing here calls the business API.
function mountPreferenceStudy(host, study, {embedded=false, saveFile, illustration} = {}) {
  const scenes = study.scenes;
  const storageKey = 'weibu:study:' + study.edition;
  const letters = 'ABCD';
  let storage;
  try { storage = embedded ? window.sessionStorage : window.localStorage; } catch {}
  function shuffled(options) {
    const ids = options.map(o => o.id);
    for (let n = ids.length; n > 1; n--) {
      const j = Math.floor(Math.random()*n);
      [ids[n-1],ids[j]] = [ids[j],ids[n-1]];
    }
    return ids;
  }
  function fresh() {
    return {index:0, answers:scenes.map(s =>
      ({order:shuffled(s.options),status:'unanswered',accepted:[],note:''}))};
  }
  function restore() {
    try {
      const d = JSON.parse(storage.getItem(storageKey));
      if (!Number.isInteger(d.index) || d.index < 0 || d.index > scenes.length ||
          !Array.isArray(d.answers) || d.answers.length !== scenes.length) throw Error();
      return {index:d.index, answers:d.answers.map((x,i) => {
        const ids = scenes[i].options.map(o=>o.id);
        const subset = a => Array.isArray(a) && new Set(a).size === a.length && a.every(v=>ids.includes(v));
        if (!subset(x.order) || x.order.length !== ids.length || !subset(x.accepted) ||
            !['unanswered','accepted','none','skipped'].includes(x.status) ||
            (x.status === 'accepted') !== (x.accepted.length > 0) ||
            typeof x.note !== 'string' || x.note.length > 500) throw Error();
        return {order:x.order,accepted:x.accepted,status:x.status,note:x.note};
      })};
    } catch { return fresh(); }
  }
  let state = restore();
  let reviewing = false;
  const find = selector => host.querySelector(selector);
  function text(parent, tag, content, className) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    el.textContent = content;
    parent.append(el);
    return el;
  }
  function action(parent, caption, className, run) {
    const button = text(parent,'button',caption,className);
    button.type = 'button';
    button.onclick = run;
    return button;
  }
  function persist() {
    const label = find('.study-local');
    try {
      storage.setItem(storageKey,JSON.stringify(state));
      label.textContent = embedded ? '仅在本次打开期间暂存，退出应用前请导出。'
        : '选择和备注只留在本机，可随时导出或清空。';
    } catch {
      label.textContent = '此处无法保存进度，关闭前请导出反馈。';
    }
  }
  function count() {
    const tally = {accepted:0,none:0,skipped:0,unanswered:0,multiple:0};
    for (const a of state.answers) {
      tally[a.status]++;
      if (a.accepted.length>1) tally.multiple++;
    }
    return {...tally,answered:tally.accepted+tally.none,total:scenes.length};
  }
  function feedback() {
    return {format:'weibu.preference.v1',edition:study.edition,summary:count(),questions:scenes.map((s,i)=>{
      const answer = state.answers[i];
      // Keep the mapping after the screen order was randomized. An unselected alternative
      // is not an explicit rejection. Notes are the user's words, never model instructions.
      return {id:s.id,topic:s.title,context:s.context,prompt:s.input,
        options:answer.order.map((id,k)=>({letter:letters[k],...s.options.find(o=>o.id===id)})),
        status:answer.status,accepted:answer.accepted,note:answer.note};
    })};
  }
  function jump(index, backToSummary=false) {
    state.index = index;
    reviewing = backToSummary;
    render();
    find('h2').focus({preventScroll:true});
    find('.study-scroll').scrollTop = 0;
  }
  function drawSample(parent, option) {
    if (option.reply) text(parent,'span',option.reply,'study-reply');
    for (const c of option.cards || []) {
      const card = text(parent,'span','','study-record');
      if (c.detail) text(card,'small',c.detail);
      text(card,'strong',c.title);
      if (c.criterion) text(card,'span',c.criterion);
    }
    if (option.choices?.length) {
      const row = text(parent,'span','','study-replies');
      for (const choice of option.choices) text(row,'span',choice);
    }
  }
  function question(body, foot) {
    const i = state.index;
    const s = scenes[i], a = state.answers[i];
    const top = text(body,'div','','study-count');
    text(top,'span',(i+1)+' / '+scenes.length+'　'+s.tag);
    action(top,'查看汇总','study-overview',()=>jump(scenes.length));
    const track = text(body,'div','','study-track');
    track.setAttribute('aria-hidden','true');
    scenes.forEach((_,j)=>text(track,'i','',j===i?'current':
      ['accepted','none'].includes(state.answers[j].status)?'filled':''));
    text(body,'h2',s.title).tabIndex = -1;
    if (s.context) text(body,'p',s.context,'study-context');
    text(body,'blockquote',s.input,'study-request');
    const prompt = text(body,'div','','study-prompt');
    text(prompt,'strong','你愿意用哪些回应？');
    text(prompt,'small','可多选');
    const choices = text(body,'div','','study-options');
    choices.setAttribute('role','group');
    choices.setAttribute('aria-label','标出能接受的回应，可多选');
    const change = (status,ids) => {
      a.status = status;
      a.accepted = ids;
      refresh();
    };
    const toggles = a.order.map((id,k)=>{
      const button = action(choices,'','study-option',()=>{
        const ids = a.order.filter(v=>v===id ? !a.accepted.includes(v) : a.accepted.includes(v));
        change(ids.length ? 'accepted' : 'unanswered',ids);
      });
      button.dataset.answer = letters[k];
      const label = text(button,'span',letters[k],'study-letter');
      label.setAttribute('aria-label','回应 '+letters[k]);
      drawSample(text(button,'span','','study-copy'),s.options.find(o=>o.id===id));
      return button;
    });
    const extra = text(body,'div','','study-extra');
    const none = action(extra,'都不满意','study-none',()=>change(a.status==='none'?'unanswered':'none',[]));
    const memo = action(extra,'补充意见','study-note-button',()=>{
      field.hidden = !field.hidden;
      memo.setAttribute('aria-expanded',String(!field.hidden));
      if (!field.hidden) field.focus();
    });
    const field = text(body,'textarea','','study-note');
    field.placeholder = '例如，想保留哪一部分，或希望微步怎么做？';
    field.setAttribute('aria-label','补充意见，可选，最多 500 字符');
    field.rows = 3;
    field.maxLength = 500;
    field.value = a.note;
    field.hidden = !a.note;
    memo.setAttribute('aria-expanded',String(!field.hidden));
    field.oninput = () => { a.note = field.value; refresh(); };
    const help = text(body,'div','','study-help');
    text(help,'span','场景是虚构的，回答来自模型实测。卡片经过简化，试选不会更改设置。');
    text(help,'span','','study-local');
    const previous = action(foot,'上一题','study-prev',()=>jump(i-1));
    previous.disabled = i===0;
    const skip = action(foot,'跳过','study-skip',()=>{
      a.status='skipped';
      a.accepted=[];
      jump(reviewing?scenes.length:i+1);
    });
    const next = action(foot,reviewing?'返回汇总':i+1===scenes.length?'看汇总':'下一题',
      'study-primary',()=>jump(reviewing?scenes.length:i+1));
    function refresh() {
      toggles.forEach((el,k)=>el.setAttribute('aria-pressed',String(a.accepted.includes(a.order[k]))));
      none.setAttribute('aria-pressed',String(a.status==='none'));
      memo.textContent = a.note ? '已写意见' : '补充意见';
      next.disabled = a.status==='unanswered' && !reviewing;
      skip.textContent = a.status==='accepted'||a.status==='none' ? '改为跳过' : '跳过';
      skip.setAttribute('aria-label',skip.textContent+'，保留备注');
      persist();
    }
    refresh();
  }
  function overview(body,foot) {
    const c = count();
    const top = text(body,'div','','study-count');
    text(top,'span','偏好小记');
    if (illustration) {
      const img = text(top,'img','','study-swallow');
      img.src = illustration;
      img.alt = '';
    }
    text(body,'h2','答了 '+c.answered+' 题').tabIndex = -1;
    text(body,'p','可接受多种回应 '+c.multiple+' 题，均不满意 '+c.none+' 题。跳过 '+c.skipped+' 题，未答 '+c.unanswered+' 题。','study-context');
    const list = text(body,'div','','study-results');
    state.answers.forEach((a,i)=>{
      const row = action(list,'','study-jump',()=>jump(i,true));
      text(row,'span',(i+1)+'　'+scenes[i].title);
      const accepted = a.order.map((id,k)=>a.accepted.includes(id)?letters[k]:'').filter(Boolean);
      const label = {unanswered:'未答',skipped:'跳过',none:'均不满意',accepted:accepted.join('、')}[a.status];
      text(row,'small',(a.note?'含意见 · ':'')+label);
    });
    text(body,'p','点任意一题可修改。文件包括情境、选项、选择和原文备注。请在导出后自行交给研发助手，本页不会上传。','study-context');
    const help = text(body,'div','','study-help');
    text(help,'span','','study-local');
    const status = text(body,'p','','study-status');
    status.setAttribute('role','status');
    const data = JSON.stringify(feedback(),null,2);
    const manual = text(body,'textarea','','study-note');
    manual.hidden = true;
    manual.readOnly = true;
    manual.value = data;
    manual.rows = 5;
    manual.setAttribute('aria-label','反馈 JSON，可长按全选并复制');
    const fallback = () => {
      manual.hidden = false;
      manual.focus();
      manual.select();
      status.textContent='请复制下方内容。';
    };
    const extra = text(body,'div','','study-extra');
    action(extra,'复制结果','study-copy-json',async()=>{
      try {
        await navigator.clipboard.writeText(data);
        status.textContent='已复制反馈 JSON。';
      } catch { fallback(); }
    });
    const reset = action(extra,'清空选择和备注','study-clear',()=>{
      confirm.hidden = false;
      reset.hidden = true;
      cancel.focus();
    });
    const confirm = text(body,'div','','study-confirm');
    confirm.hidden = true;
    text(confirm,'strong','清空本页的选择和备注？');
    const cancel = action(confirm,'保留','study-cancel',()=>{
      reset.hidden = false;
      confirm.hidden = true;
      reset.focus();
    });
    action(confirm,'确认清空','study-erase',()=>{
      try { storage.removeItem(storageKey); } catch {}
      state = fresh();
      jump(0);
    });
    const first = state.answers.findIndex(a=>a.status==='unanswered');
    action(foot,first===-1?'再看看':'继续回答','study-prev',()=>jump(first===-1?0:first));
    const download = action(foot,'导出 JSON','study-primary',()=>{
      try {
        const name = 'weibu-preferences-'+new Date().toISOString().slice(0,10).replace(/-/g,'')+'.json';
        if (saveFile) { saveFile(name,data,status,download); return; }
        const url = URL.createObjectURL(new Blob([data],{type:'application/json;charset=utf-8'}));
        const a = text(host,'a','');
        a.download = name;
        a.href = url;
        a.click();
        a.remove();
        setTimeout(()=>URL.revokeObjectURL(url),30000);
        status.textContent = '已发起下载。如果浏览器不支持，请点「复制结果」。';
      } catch { fallback(); }
    });
    persist();
  }
  function render() {
    host.textContent = '';
    const body = text(host,'div','','study-scroll');
    const foot = text(host,'div','','study-foot');
    if (state.index < scenes.length) question(body,foot);
    else overview(body,foot);
  }
  render();
}
