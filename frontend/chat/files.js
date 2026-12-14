// The browser only opens files the person explicitly chose. No file URLs,
// remote attachment fetch, camera permissions, or background uploads.
const maxFileBytes = 3*1024*1024;
function canChooseFiles() {
  // A remotely hosted development preview does not receive local files.
  return Boolean(window.WeibuQueueUI) &&
    ['127.0.0.1','localhost','[::1]'].includes(location.hostname);
}
function fileChooser() {
  return `<input id="fileInput" type="file" hidden multiple
      accept="image/png,image/jpeg,image/webp,application/pdf,text/plain,text/markdown,.md,.txt">
    <button id="attachFiles" type="button" aria-label="添加图片或文件" title="图片和文件">${icon('clip',23)}</button>`;
}
function fileSize(size) {
  return size>=1048576 ? (size/1048576).toFixed(1)+' MB' : Math.max(1,Math.ceil(size/1024))+' KB';
}
function fileLabel(file) {
  const type = {'text/plain':'TXT','text/markdown':'Markdown','application/pdf':'PDF',
    'image/png':'PNG','image/jpeg':'JPG'}[file.type] || '文件';
  return type+' · '+fileSize(file.size);
}
function intoBase64(blob) {
  return new Promise((resolve,reject)=>{
    const file = new FileReader();
    file.onerror = file.onabort = () => reject(Error('未能读取文件，请重新选择。'));
    file.onload = () => resolve(file.result.slice(file.result.indexOf(',')+1));
    file.readAsDataURL(blob);
  });
}
async function packedPhoto(source) {
  // Rerasterize in orientation-correct pixels. This also drops the original
  // EXIF fields (including GPS). Never submit the untouched camera file.
  if (source.size>16*1024*1024) throw Error('图片超过 16 MB，请选择小一些的图片。');
  const head=new Uint8Array(await source.slice(0,12).arrayBuffer());
  const magic=String.fromCharCode(...head);
  const png = magic.startsWith('\x89PNG\r\n\x1a\n');
  if (!png && !magic.startsWith('\xff\xd8\xff') &&
      !(magic.startsWith('RIFF') && magic.endsWith('WEBP')))
    throw Error('请选择 JPEG、PNG 或 WebP 图片。');
  const photo = new Image(), url=URL.createObjectURL(source);
  try {
    await new Promise((resolve,reject)=>{
      photo.onload=resolve;
      photo.onerror=()=>reject(Error('图片打不开，请选择其他图片。'));
      photo.src=url;
    });
    const w=photo.naturalWidth, h=photo.naturalHeight;
    if (!w || !h || w*h>50000000) throw Error('图片尺寸太大，请缩小后再试。');
    const canvas=document.createElement('canvas');
    for (const side of [2048,1540,1120]) {
      const k=Math.min(1,side/Math.max(w,h));
      canvas.width=Math.max(1,Math.round(w*k));
      canvas.height=Math.max(1,Math.round(h*k));
      const g=canvas.getContext('2d');
      if (!g) throw Error('未能处理图片。');
      g.fillStyle='#fff';
      g.fillRect(0,0,canvas.width,canvas.height);
      g.drawImage(photo,0,0,canvas.width,canvas.height);
      const encode = type => new Promise(resolve=>canvas.toBlob(resolve,type,.88));
      if (png && side===2048) {
        const copy=await encode('image/png');
        if (copy && copy.size<=950000) return copy;
      }
      const copy=await encode('image/jpeg');
      if (copy && copy.size<=1500000) return copy;
    }
    throw Error('压缩后的图片仍然太大，请裁剪后再试。');
  } finally {
    URL.revokeObjectURL(url);
    photo.removeAttribute('src');
  }
}
async function packLetterFile(source) {
  if (!source.size) throw Error('文件是空的。');
  let name = source.name.trim();
  if (!name || name==='.' || name==='..' || Array.from(name).length>128 ||
      /[\/\\\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(name))
    throw Error('请简化文件名后再选。');
  let data=source, type, textLength=0;
  if (/\.(?:png|jpe?g|webp)$/i.test(name) || /^image\/(png|jpeg|webp)$/.test(source.type)) {
    data=await packedPhoto(source);
    type=data.type;
    name=Array.from(name.replace(/\.[^.]+$/,'')).slice(0,124).join('')+(type==='image/png'?'.png':'.jpg');
  } else if (/\.pdf$/i.test(name) || source.type==='application/pdf') {
    if (source.size>maxFileBytes) throw Error('PDF 超过 3 MB，请选较小的文档。');
    const start=await source.slice(0,5).text(), end=await source.slice(-1024).text();
    if (start!=='%PDF-' || !end.includes('%%EOF')) throw Error('这个 PDF 可能损坏了，请检查文件。');
    type='application/pdf';
    if (!/\.pdf$/i.test(name)) name=Array.from(name).slice(0,124).join('')+'.pdf';
  } else if (/\.(?:txt|md|markdown)$/i.test(name) || /^text\/(plain|markdown)$/.test(source.type)) {
    if (source.size>96*1024) throw Error('文本过长，单次可读 24,000 个字。');
    type=/\.(?:md|markdown)$/i.test(name) ? 'text/markdown' : 'text/plain';
    let value;
    try { value=new TextDecoder('utf-8',{fatal:true}).decode(await source.arrayBuffer()); }
    catch { throw Error('请用 UTF-8 编码保存文稿再试。'); }
    if (!value.trim() || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(value))
      throw Error('请选有内容的纯文本文稿。');
    textLength=Array.from(value).length;
  } else throw Error('可添加 JPEG、PNG、WebP、PDF、TXT 或 Markdown 文件。');
  const base64=await intoBase64(data);
  return {name,type,size:data.size,base64,textLength};
}
function inspectFile(part) {
  const proof=$('#filePreview');
  proof.innerHTML=`<h3 tabindex="-1">${esc(part.name)}</h3>
    <p>${fileLabel(part)}</p><button class="text-button">回到聊天</button>`;
  const back=proof.querySelector('button');
  back.onclick=()=>showChatPanel();
  if (part.type.startsWith('image/')) {
    const image=new Image();
    image.alt=part.name;
    image.src='data:'+part.type+';base64,'+part.base64;
    proof.insertBefore(image,back);
  } else {
    const copy=document.createElement('p');
    const bytes=Uint8Array.from(atob(part.base64),c=>c.charCodeAt(0));
    copy.textContent=part.textLength ? new TextDecoder().decode(bytes)
      : '将发送完整的 PDF。微步暂不在这里预览 PDF 内页。';
    proof.insertBefore(copy,back);
  }
  showChatPanel('file');
}
function attachPicker(input, changed, syncSend, hasExcerpt) {
  const picker=$('#fileInput'), trigger=$('#attachFiles'), tray=$('#draftFiles');
  if (!picker) return {refresh() {},busy:()=>false};
  let busy=false;
  function error(text) {
    const issue=$('#chatError');
    issue.hidden=!text;
    issue.textContent=text;
  }
  function refresh() {
    const parts=state.draftFiles;
    tray.hidden=!parts.length && !busy;
    trigger.disabled=busy;
    trigger.setAttribute('aria-busy',String(busy));
    tray.textContent='';
    tray.closest('.chat-sheet').classList.toggle('with-files',!tray.hidden);
    if (tray.hidden) return;
    const labels=parts.map((f,i)=>{
      const mark=f.type.startsWith('image/') ?
        `<img alt="" src="data:${f.type};base64,${f.base64}">` : icon('folio',24);
      return `<div class="file-token">
        <button type="button" data-inspect-file="${i}" aria-label="查看${esc(f.name)}">
          ${mark}<span><b>${esc(f.name)}</b><small>${fileLabel(f)}</small></span>
        </button>
        <button type="button" data-discard="${i}" aria-label="移除${esc(f.name)}"${busy ? ' disabled' : ''}>${chatGlyph('close')}</button>
      </div>`;
    });
    const note=busy ? '正在本机整理附件…' : chatReadOnly ? '仅保存在本机' : '发送后交给所连模型，改动需确认';
    tray.innerHTML=`<div class="file-run">${labels.join('')}</div>
      <div class="file-notice"><small role="status">${note}</small>
        ${busy ? '' : '<button type="button" data-summarize>概括内容</button>'}</div>`;
    for (const target of tray.querySelectorAll('[data-inspect-file]'))
      target.onclick=()=>inspectFile(parts[+target.dataset.inspectFile]);
    for (const button of tray.querySelectorAll('[data-discard]')) button.onclick=()=>{
      parts.splice(+button.dataset.discard,1);
      refresh();
      changed();
    };
    const summary=tray.querySelector('[data-summarize]');
    if (summary) summary.onclick=()=>{
      input.value+=(input.value.trim() ? '\n' : '')+'请帮我概括附件的内容。';
      changed();
      input.focus();
    };
    const run=tray.querySelector('.file-run');
    run.classList.toggle('pair',parts.length===2);
    if (parts.length>2) run.scrollLeft=run.scrollWidth;
  }
  async function add(chosen) {
    if (!chosen.length || busy) return;
    if (hasExcerpt()) return error('请先发送或移除摘录，再添加原件。');
    if (state.draftFiles.length+chosen.length>3) return error('每条消息最多 3 份附件。');
    busy=true;
    error('');
    refresh();
    syncSend();
    const before=state.draftFiles;
    try {
      const parts=before.slice();
      for (const source of chosen) {
        const file=await packLetterFile(source);
        if (!input.isConnected || state.draftFiles!==before) return;
        parts.push(file);
        if (parts.reduce((n,f)=>n+f.size,0)>maxFileBytes)
          throw Error('本次选择没有添加，处理后的附件合计不能超过 3 MB。');
        if (parts.reduce((n,f)=>n+f.textLength,0)>24000)
          throw Error('本次选择没有添加，文稿合计不能超过 24,000 字。');
      }
      state.draftFiles=parts;
      changed();
    } catch (e) {
      if (input.isConnected) error(e.message);
    } finally {
      busy=false;
      if (input.isConnected) { refresh(); syncSend(); }
    }
  }
  trigger.onclick=()=>hasExcerpt()?error('请先发送或移除摘录，再添加原件。'):picker.click();
  picker.onchange=()=>{
    const chosen=Array.from(picker.files||[]);
    picker.value='';
    add(chosen);
  };
  input.addEventListener('paste',e=>{
    const files=Array.from(e.clipboardData?.files||[]);
    if (files.length) {e.preventDefault(); add(files);}
  });
  return {refresh,busy:()=>busy};
}
function receivedFiles(parts) {
  const el=document.createElement('div');
  el.className='message-files';
  for (const file of parts) {
    const row=document.createElement('div');
    row.innerHTML=icon(file.type.startsWith('image/') ? 'photo' : 'folio',17);
    const title=document.createElement('span');
    title.textContent=file.name;
    const detail=document.createElement('small');
    detail.textContent=fileLabel(file);
    row.append(title,detail);
    el.append(row);
  }
  return el;
}
