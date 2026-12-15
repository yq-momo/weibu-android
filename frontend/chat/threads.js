// Only the active conversation's words come from the history endpoint.
// Switching letters never cancels work or changes the shared business state.
const conversationStore = 'weibu-current-chat-v1';
function lastConversation() {
  try {
    const id = window.WeibuPendingChat?.current?.() || sessionStorage.getItem(conversationStore);
    if (id && /^chat-[a-zA-Z0-9_-]{1,120}$/.test(id)) return id;
  } catch {}
  return 'main';
}
function rememberConversation(id) {
  try {
    if (window.WeibuPendingChat?.selectConversation) window.WeibuPendingChat.selectConversation(id);
    else sessionStorage.setItem(conversationStore,id);
  } catch {}
}
function sameConversation(record) {
  return (record.conversationId || 'main') === state.conversationId;
}
function conversationHeader(title) {
  const queue = Boolean(window.WeibuQueueUI);
  const bearing = queue ? `<button id="chatThreads" aria-controls="threadPanel" aria-expanded="false"
    aria-label="与微步聊聊，历史聊天">${title}${icon('down',14)}</button>` : title;
  return `<div class="sheet-head">
    <h2 id="sheet-title">${bearing}</h2>
    <button class="head-quote" data-choose-refs aria-label="引用页面内容">${icon('link',19)}<span>引用</span></button>
    ${queue ? `<button id="newChat" aria-label="新建聊天" title="新建聊天">${icon('writeLetter',22)}</button>` : ''}
    <button id="help" aria-label="使用说明" aria-expanded="false" aria-controls="chatHelp">${chatGlyph('help')}</button>
    <button id="closeChat" aria-label="关闭对话">${chatGlyph('close')}</button>
  </div>`;
}
function chatPanels() {
  return `<section id="threadPanel" class="chat-leaf" aria-label="历史聊天" hidden>
    <h3 tabindex="-1">历史聊天</h3>
    <button id="composeLetter">${icon('writeLetter',19)}<span class="ink-run">新建聊天</span></button>
    <div class="thread-lines" id="letterIndex"></div>
  </section>
  <section id="filePreview" class="chat-leaf" aria-label="本次附件" hidden></section>
  <section id="chatHelp" class="chat-leaf chat-help" aria-label="使用说明" hidden>
    <h3 tabindex="-1">与微步一起用好今天</h3>
    <h4>先说一句</h4>
    <p>轻点或上滑信封打开聊天。写下想做的事，比如“周五去还书，顺路取快递”。</p>
    <p id="chatHelpConnection" hidden></p>
    <p>“已保存”表示原话已收下。等待确认时先核对提案。执行后以回执和页面里的安排为准。</p>
    <h4>带上正在看的内容</h4>
    <p>点“引用”，或长按页面下方的微步信封。可以跨页选中行动、事项、日程、日期和个人认知，再点“引用”带回对话。</p>
    <button class="text-button" data-choose-refs>${icon('link',17)}<span class="ink-run">引用页面内容</span></button>
    <h4>调整今天</h4>
    <p>在规划的日历里，直接拖动左边的序号，或稍按行动再拖。同一区域内还没开始的行动可以换位。改变基本目标要另点“调整目标”。</p>
    <h4>回看一天</h4>
    <p>在生长页点日期打开一日笺，沿日期左右划动翻周。笺上有多个时刻时可以轻划画面。点印记，回到基本目标达成的那一分钟。</p>
    ${window.WeibuQueueUI ? `<h4>换一个话题</h4>
    <p>点右上角的书写图标新建聊天，点左上角的标题找回旧对话。新聊天不带入旧对话的前文。行动、规划与已保存的个人认知仍然共享。复盘和自省可以按需回看历史记录。</p>
    <p>各个聊天按发送顺序处理。关闭聊天不会撤回消息。未发出的草稿只在本次打开期间保留。</p>
    ${canChooseFiles() ? `<h4>图片与文件</h4>
    <p>用输入框左侧的回形针选择照片、PDF 或 UTF-8 编码的 TXT、Markdown。一次最多 3 份，处理后合计 3 MB，文本合计 24,000 字。图片会在本机缩放并重新编码。</p>
    <p>附件随原话存于本机，处理这条消息时才交给所连模型。具体可读格式取决于模型和接口。后续消息需要原件时请再次添加。附件涉及的改动需要先确认。</p>` : ''}` : ''}
    <button class="text-button" data-read-done><span class="ink-run">回到聊天</span></button>
  </section>`;
}

function showChatPanel(name = '', focus = true) {
  const sheet = $('.chat-sheet');
  if (!sheet) return;
  const previous = sheet.dataset.panel;
  if (previous === name) name = '';
  const before = previous === 'threads' ? $('#chatThreads') : $('#help');
  const messages = $('#messages');
  if (!previous && name) sheet.dataset.readTop = messages.scrollTop;
  if (name) {
    document.activeElement?.blur();
    sheet.dataset.panel = name;
  } else delete sheet.dataset.panel;
  help = name === 'help';
  $('#chatHelp').hidden = !help;
  const proof = $('#filePreview');
  proof.hidden = name!=='file';
  if (proof.hidden) proof.textContent='';
  $('#help').setAttribute('aria-expanded',String(help));
  $('#threadPanel').hidden = name !== 'threads';
  $('#chatThreads')?.setAttribute('aria-expanded',String(name === 'threads'));
  if (name === 'threads') window.WeibuQueueUI?.shelf();
  if (name) {
    const surface = name === 'threads' ? $('#threadPanel') : name === 'file' ? proof : $('#chatHelp');
    surface.scrollTop = 0;
    if (focus) surface.querySelector('h3').focus({preventScroll:true});
  } else {
    if (focus) (previous==='file' ? $('#attachFiles') : before)?.focus({preventScroll:true});
    messages.scrollTop = Number(sheet.dataset.readTop) || 0;
    window.WeibuQueueUI?.draw();
  }
}
function chooseConversation(id = '') {
  if (activeDialog !== 'chat' || chatRequest || $('#approvalList [aria-busy=true]')) return;
  if (id === state.conversationId) return showChatPanel();
  const saved = state.conversationDrafts;
  const current = currentDraft();
  if (current || state.parkedDrafts.length) {
    saved.set(state.conversationId,{current,other:state.parkedDrafts});
  } else saved.delete(state.conversationId);
  const pageDraft = saved.get(id);
  const fresh = !id;
  if (!id) id = 'chat-' + (globalThis.crypto?.randomUUID?.() ||
    Date.now()+'-'+Math.random().toString(36).slice(2));
  state.conversationId = id;
  rememberConversation(id);
  state.parkedDrafts = pageDraft?.other || [];
  saved.delete(id);
  restoreDraft(pageDraft?.current);
  activeRefs = [];
  openChat();
  if (fresh) $('#input').focus({preventScroll:true});
}
function bindChatPanels() {
  $('#help').onclick = () => showChatPanel('help');
  $('[data-read-done]').onclick = () => showChatPanel();
  if (!$('#chatThreads')) return;
  $('#chatThreads').onclick = () => showChatPanel('threads');
  $('#newChat').onclick = $('#composeLetter').onclick = () => chooseConversation();
  $('#letterIndex').onclick = e => {
    const button = e.target.closest('[data-conversation]');
    if (button) chooseConversation(button.dataset.conversation);
  };
  $('#otherThread').onclick = () => showChatPanel('threads');
}

function drawConversations(catalog, local, blocked) {
  const toggle = $('#chatThreads');
  if (!toggle) return;
  const current = state.conversationId;
  const threads = new Map(catalog.map(r=>[r.id,{...r}]));
  for (const m of local) {
    if (m.cancelled) continue;
    const id = m.conversationId || 'main';
    const item = threads.get(id) || {id,title:m.text};
    item.lastAt = m.context?.sentAt || item.lastAt;
    item.pending = true;
    threads.set(id,item);
  }
  const retain = (id,draft) => {
    const item = threads.get(id) || {id};
    item.draft = Boolean(draft);
    if (!item.title) item.title = draft?.text?.trim() || '新聊天';
    threads.set(id,item);
  };
  for (const [id,d] of state.conversationDrafts) retain(id,d.current || d.other[0]);
  retain(current,currentDraft() || state.parkedDrafts[0]);
  const list = [...threads.values()].sort((a,b) =>
    Number(b.id===current)-Number(a.id===current) ||
    (b.lastAt || '').localeCompare(a.lastAt || ''));
  const rest = list.filter(r=>r.id!==current);
  toggle.classList.toggle('has-mail',rest.some(r=>r.unread || r.approvals || r.id===blocked));
  const ping = $('#otherThread');
  if (blocked && blocked!==current && list[0]?.waiting) {
    ping.textContent = '前一条消息未送达，查看原对话';
    ping.hidden = false;
  } else ping.hidden = true;
  const title = current === 'main' && list.length === 1 ? '与微步聊聊' :
    list[0]?.lastAt ? taskShort(list[0].title,14) : '新聊天';
  const heading = toggle.querySelector('span');
  toggle.classList.toggle('specific',Boolean(list[0]?.lastAt && list.length>1));
  if (heading.textContent !== title) heading.textContent = title;
  toggle.setAttribute('aria-label', '与微步聊聊，历史聊天'+(toggle.classList.contains('has-mail')?'，有新动态':''));
  if ($('#threadPanel').hidden) return;
  const index = $('#letterIndex'), before = index.querySelector(':focus')?.dataset.conversation;
  const contents = list.map(t=>{
    const first = String(t.title || '新聊天').replace(/\s+/g,' ').trim();
    const date = t.lastAt && dayInLetters(t.lastAt);
    const badges = [t.draft && '草稿',t.unread && '未读',t.approvals && '待确认',
      t.id===blocked ? '发送受阻' : t.pending ? '等待提交' : t.waiting ? (t.setup ? '等待连接' : '待处理') : '']
      .filter(Boolean);
    return `<button data-conversation="${esc(t.id)}" aria-pressed="${t.id===current}">
      <span>${esc(taskShort(first,42))}</span>
      <small>${date ? `<time>${esc(date)}</time>` : ''}${badges.map(s=>`<b>${s}</b>`).join('')}</small>
    </button>`;
  }).join('');
  if (contents !== index.rendered) {
    index.innerHTML = index.rendered = contents;
    if (before) [...index.children].find(b=>b.dataset.conversation===before)?.focus({preventScroll:true});
  }
}
function dayInLetters(value) {
  try {
    return new Date(value).toLocaleString('zh-CN',{timeZone:businessSnapshot?.raw.timeZone || 'Asia/Shanghai',
      month:'short',day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
  } catch { return ''; }
}
