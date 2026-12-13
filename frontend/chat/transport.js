/* The host may supply weibuChatRespond directly or install this HTTP adapter.
 * POST JSON {text,refs,history,context,expectedRevision}; return JSON {text,persisted} or NDJSON events:
 * {type:"status",text}, {type:"delta",text}, {type:"done",text?}, {type:"error",text?}.
 * The backend performs authorized operations before describing results. */
window.createWeibuChatTransport = function (endpoint) {
  const url = new URL(endpoint,location.href);
  if (!['https:', 'http:'].includes(url.protocol)) throw Error('Invalid AI endpoint');
  return async function (payload, { signal, onStatus, onDelta }) {
    const res = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/x-ndjson, application/json',
      },
      body: JSON.stringify(payload),
      signal,
      credentials: 'same-origin',
    });
    if (!res.ok) throw Error('AI HTTP ' + res.status);
    if (!res.headers.get('content-type')?.includes('application/x-ndjson')) {
      const data = await res.json();
      if (typeof data.text !== 'string' || !data.text.trim()) throw Error('Empty reply');
      return {
        text: data.text,
        persisted: data.persisted === true,
        jobId: data.jobId,
        jobStatus: data.jobStatus,
        pending: data.pending === true,
        approvalRequired: data.approvalRequired === true,
      };
    }
    if (!res.body) throw Error('Missing response stream');
    const reader = res.body.getReader(),
      decoder = new TextDecoder();
    let buffer = '',
      reply = '',
      finished = false,
      persisted = false;
    function consume(line) {
      if (!line.trim() || finished) return;
      const event = JSON.parse(line);
      switch (event.type) {
        case 'status':
          if (typeof event.text === 'string') onStatus(event.text);
          break;
        case 'delta':
          if (typeof event.text === 'string') {
            reply += event.text;
            onDelta(event.text);
          }
          break;
        case 'done':
          if (typeof event.text === 'string') reply = event.text;
          persisted = event.persisted === true;
          finished = true;
          break;
        case 'error':
          throw Error('AI service error');
      }
    }
    try {
      while (!finished) {
        const { value, done } = await reader.read();
        if (done) {
          buffer += decoder.decode();
          break;
        }
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf('\n')) >= 0) {
          const line = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 1);
          consume(line);
          if (finished) break;
        }
      }
      if (!finished && buffer.trim()) consume(buffer);
      if (!finished) throw Error('Incomplete AI stream');
      return { text: reply, persisted };
    } finally {
      try {
        await reader.cancel();
      } catch {}
    }
  };
};
