// Keep the original file outside the durable queue. Only the reviewed excerpt
// becomes input evidence, explicitly separated from the user's own message.
const materialKinds = {image:'图片', pdf:'PDF', docx:'Word 文档', text:'文字'};
const materialLimit = 4 * 1024 * 1024;
function materialLayout() {
  return `<div id="mindDraft" hidden></div>
    <div id="mindTools" hidden>
      <button id="mindChoose">${icon('link',19)}<span class="ink-run">先核对摘录</span></button>
      <button id="mindDiscuss" aria-pressed="false">${icon('ai',19)}<span class="ink-run">只讨论</span></button>
    </div>
    <input id="mindFile" type="file" hidden
      accept="image/jpeg,image/png,image/webp,application/pdf,text/plain,.md,.csv,.docx">
    <section id="mindReview" aria-label="核对资料" hidden></section>`;
}

function materialFileType(file) {
  const name = file.name.toLowerCase();
  if (/^image\/(jpeg|webp|png)$/.test(file.type) || /\.(jpe?g|webp|png)$/.test(name)) return 'image';
  if (file.type === 'application/pdf' || name.endsWith('.pdf')) return 'pdf';
  if (name.endsWith('.docx')) return 'docx';
  if (/\.(txt|md|csv)$/.test(name) || /^text\/(plain|markdown|csv)$/.test(file.type)) return 'text';
  throw Error('支持 JPG、PNG、WebP、PDF、DOCX、TXT、MD 或 CSV。');
}

async function materialBytes(file,kind) {
  if (!file.size || file.size > (kind === 'image' ? 12*1024*1024 : materialLimit))
    throw Error('图片请控制在 12 MB 以内，文档请控制在 4 MB 以内。');
  let blob = file;
  if (kind === 'image') {
    // Re-encode locally, discarding camera metadata and keeping text legible.
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      await new Promise((resolve,reject) => {
        img.onload = resolve;
        img.onerror = () => reject(Error('图片打不开，请换一张截图。'));
        img.src = url;
      });
      if (img.naturalWidth*img.naturalHeight>50000000)
        throw Error('图片像素太多，请先裁剪内容区域。');
      const scale = Math.min(1,2304/Math.max(img.naturalWidth,img.naturalHeight));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(img.naturalWidth*scale));
      canvas.height = Math.max(1, Math.round(img.naturalHeight*scale));
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = 'white';
      ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(img,0,0,canvas.width,canvas.height);
      blob = await new Promise(resolve => canvas.toBlob(resolve,'image/jpeg',.91));
      canvas.width = canvas.height = 0;
    } finally {
      URL.revokeObjectURL(url);
    }
  }
  if (!blob || blob.size>materialLimit) throw Error('处理后文件仍超过 4 MB，请截取需要的部分。');
  return new Promise((resolve,reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(Error('没有读到文件，请重新选择。'));
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.readAsDataURL(blob);
  });
}

function mountMaterial(input, getContext, sync, files) {
  const panel = $('#mindReview'), draft = $('#mindDraft'), picker = $('#mindFile'),
    tools = $('#mindTools'), more = $('#mindMore'), discuss = $('#mindDiscuss');
  const sheet = $('#sheet');
  let attempt = 0, rendered = null;
  const choose = $('#mindChoose');
  choose.hidden = !canChooseFiles();
  const suggest = '请把材料中明确要我做的事和时间完整的日程整理成提案，先给我确认。';
  const discussOnly = '请提炼资料里的要点和仍需确认的信息。';
  function toggle(open) {
    tools.hidden = !open;
    more.setAttribute('aria-expanded', String(open));
  }
  function hideReview() {
    ++attempt;
    panel.replaceChildren();
    panel.hidden = true;
    sheet.classList.remove('reading-material');
    if ($('#chatThreads')) $('#chatThreads').disabled=false;
    more.focus({preventScroll:true});
  }
  function showPanel(title,content) {
    toggle(false);
    panel.hidden = false;
    sheet.classList.add('reading-material');
    if ($('#chatThreads')) $('#chatThreads').disabled=true;
    panel.innerHTML = `<div class="mind-review-head"><h3>${esc(title)}</h3>
      <button class="text-button" id="mindCancel">取消</button></div>${content}`;
    $('#mindCancel').onclick = hideReview;
    panel.scrollTop = 0;
    $('#mindCancel').focus({preventScroll:true});
  }
  function showError(message) {
    showPanel('未能读取', `<p role="alert">${esc(message)}</p>
      <button id="mindRetry" class="text-button">重新选择文件</button>`);
    $('#mindRetry').onclick = () => picker.click();
  }
  function review(doc) {
    showPanel('核对'+materialKinds[doc.kind]+'摘录', `
      <p id="mindReviewNote">${doc.truncated ? '内容较长，仅列出前 12000 字。' : ''}请核对日期、数字和责任人。只有下面的文字会随消息保存。</p>
      <textarea id="mindText" aria-label="资料摘录" aria-describedby="mindReviewNote" spellcheck="false"></textarea>
      <p id="mindReviewError" role="alert" hidden></p>
      <div class="mind-review-actions">
        <button type="button" id="mindAttach" class="primary">加入草稿</button>
      </div>`);
    const excerpt = $('#mindText'), attach = $('#mindAttach');
    excerpt.value = doc.text;
    const validate = () => {
      const text = excerpt.value.trim();
      const valid = Array.from(text).length <= 12000 &&
        !/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(text);
      attach.disabled = !text || !valid;
      $('#mindReviewError').hidden = valid;
      $('#mindReviewError').textContent = '请缩短至 12000 字内并移除异常字符。';
    };
    excerpt.oninput = validate;
    validate();
    attach.onclick = () => {
      const context = getContext();
      if (!input.isConnected || files.busy() || state.draftFiles.length) return;
      context.material = {kind:doc.kind, text:excerpt.value.trim()};
      if (!input.value.trim()) input.value = context.entry ? discussOnly : suggest;
      hideReview();
      sync();
      input.focus();
      input.setSelectionRange(input.value.length,input.value.length);
    };
  }

  async function readFile(file) {
    if (!file) return;
    const id = ++attempt;
    const live = () => panel.isConnected && id===attempt;
    try {
      const kind = materialFileType(file);
      const remote = ['image','pdf'].includes(kind);
      showPanel('准备资料', '<p role="status">在本机读取文件…</p>');
      const recipient = {};
      if (remote) {
        const config = await readModelConfig();
        if (!live()) return;
        if (!config.configured || !config.endpoint || !config.model || config.readOnly)
          throw Error('图片和 PDF 需要支持文件的模型。请先设置 AI 连接，或选择可以在本机读取的文字、DOCX。');
        recipient.endpoint=config.endpoint;
        recipient.model=config.model;
      }
      const data = await materialBytes(file,kind);
      if (!live()) return;
      const extract = async () => {
        if (!live()) return;
        showPanel('读取'+materialKinds[kind],`<p role="status">${remote
          ? '已发给选定的模型识别，暂时不会修改待办。关闭页面无法撤回已发送的文件。'
          : '正在本机读取正文…'}</p>`);
        try {
          const r = await fetch('/api/material', {method:'POST',
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify({kind,data,...(remote ? {recipient} : {})})});
          const body = await r.json();
          if (!live()) return;
          if (!r.ok || !body.ok) throw Error(body.error || '识别未完成，请换个文件试试。');
          review(body);
        } catch (e) {
          if (live()) showError(e.message || '无法连接本机服务，请重新打开微步。');
        }
      };
      if (!remote) return extract();
      const target = new URL(recipient.endpoint).host;
      const preview = kind==='image'
        ? `<img alt="准备发送的图片" class="mind-preview" src="data:image/jpeg;base64,${data}">`
        : `<strong class="mind-filename">${esc(file.name)}</strong>`;
      showPanel('识别'+materialKinds[kind],`${preview}
        <p>将${kind==='image' ? '上面的图片' : '整份 PDF'}发送给 <strong>${esc(target)}</strong> 的 ${esc(recipient.model)}。</p>
        <p>不附带聊天记录。识别后可编辑文字，发送消息前不会写入待办。</p>
        <div class="mind-review-actions"><button id="mindExtract" class="primary">发送并识别</button></div>`);
      $('#mindExtract').onclick = extract;
    } catch (e) {
      if (live()) showError(e.message || '读取失败，请重新选择。');
    }
  }

  more.onclick = () => toggle(tools.hidden);
  choose.onclick = () => {
    if (!canChooseFiles() || files.busy() || state.draftFiles.length)
      return notify('请先处理原附件，再核对摘录');
    picker.click();
  };
  picker.onchange = () => {
    if (!canChooseFiles() || files.busy() || state.draftFiles.length) return;
    const file = picker.files[0];
    picker.value = '';
    readFile(file);
  };
  discuss.onclick = () => {
    const ctx = getContext();
    if (ctx.entry?.via === 'toggle') delete ctx.entry;
    else if (!ctx.entry) ctx.entry = {type:'discuss',kind:'chat',via:'toggle'};
    if (ctx.material && (input.value===suggest || input.value===discussOnly))
      input.value = ctx.entry ? discussOnly : suggest;
    toggle(false);
    sync();
    input.focus();
  };
  function refresh() {
    const {material,entry} = getContext();
    choose.disabled = Boolean((entry && entry.type!=='discuss') || state.draftFiles.length);
    if (rendered && rendered.material===material && rendered.entry===entry) return;
    rendered = {material,entry};
    const on = entry?.type === 'discuss';
    discuss.disabled = Boolean(entry && entry.via !== 'toggle');
    discuss.setAttribute('aria-pressed',String(on));
    draft.hidden = !(material || on);
    draft.innerHTML = (on ? `<button id="mindRead">只讨论 · 不修改${chatGlyph('close')}</button>` : '')
      + (material ? `<button id="mindExcerpt">${esc(materialKinds[material.kind])}摘录 · 核对</button>
        <button id="mindRemove" aria-label="移除资料">${chatGlyph('close')}</button>` : '');
    if ($('#mindRead')) $('#mindRead').onclick = () => entry.via==='toggle' ? discuss.click() : $('#endEntry').click();
    if (material) {
      $('#mindExcerpt').onclick = () => review(material);
      $('#mindRemove').onclick = () => {
        delete getContext().material;
        if (input.value===suggest || input.value===discussOnly) input.value='';
        sync();
      };
    }
  }
  return {refresh, reset:() => toggle(false)};
}
