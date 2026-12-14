// The existing outbox keeps just the words and an attachment manifest.
// Commit the index last. Reopening a WebView must never turn a file send
// into a plain-text send, even if the service port or process changed.
const filesPrefix='weibu-chat-parts-v1:';
const pieceSize=96*1024;
function discardFileParts(id) {
  try {
    if (window.WeibuPendingChat) window.WeibuPendingChat.removeParts?.(id);
    else localStorage.removeItem(filesPrefix+id);
  } catch {}
}
function storeFileParts(message,files) {
  if (!files.length) return true;
  const bridge=window.WeibuPendingChat, id=message.requestId;
  // Keep even a filename on a UTF-16 surrogate boundary intact when the
  // Android bridge encodes each individual piece to UTF-8.
  const raw=JSON.stringify(files.map(({name,type,base64})=>({name,type,base64})))
    .replace(/[^\x20-\x7e]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
  try {
    message.parts=Math.ceil(raw.length/pieceSize);
    if (bridge) {
      for (let i=0;i<message.parts;i++) {
        if (!bridge.putPart(id,i,raw.slice(i*pieceSize,(i+1)*pieceSize))) throw Error('storage');
      }
    } else localStorage.setItem(filesPrefix+id,raw);
    return true;
  } catch {
    discardFileParts(id);
    return false;
  }
}
function outboxRequest(m) {
  const body={text:m.text,requestId:m.requestId,refs:m.refs,context:m.context,
    ...(m.conversationId ? {conversationId:m.conversationId} : {})};
  if (!m.parts && !m.attachments) return body;
  if (!Number.isInteger(m.parts) || m.parts<=0 || m.parts>45) throw Error('missing file parts');
  let raw='';
  const bridge=window.WeibuPendingChat;
  if (bridge) {
    for (let i=0;i<m.parts;i++) {
      const part=bridge.getPart(m.requestId,i);
      if (!part) throw Error('missing file part');
      raw+=part;
    }
  } else raw=localStorage.getItem(filesPrefix+m.requestId);
  body.attachments=JSON.parse(raw);
  if (!Array.isArray(body.attachments) || !body.attachments.length ||
      m.attachments?.length!==body.attachments.length ||
      body.attachments.some((part,i)=>part.name!==m.attachments[i].name ||
        part.type!==m.attachments[i].type || atob(part.base64).length!==m.attachments[i].size))
    throw Error('incomplete attachment');
  return body;
}
