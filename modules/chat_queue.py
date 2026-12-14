"""Durable local chat queue. A single worker processes captured input in FIFO order."""
import json, threading
from mind_receipts import attach
from contextlib import nullcontext
from gateway import MANUAL_RECEIPT, ConfigurationChanged, GatewayBusiness, ModelError, execute_claimed_chat
from chat_state import BLOCKING_ERRORS, interpret, waiting_for_approval
from read_snapshot import read_snapshot
from service import now, Conflict

ERRORS={'auth':'API 认证或权限失败','not_found':'接口或模型不存在','rate_limit':'模型额度或速率受限','redirect':'API 地址发生重定向','request_rejected':'模型拒绝请求','tls':'TLS 连接失败','response_format':'模型响应格式不兼容','timeout':'模型响应超时','dns':'无法解析模型地址','network':'无法连接模型服务','provider_error':'模型服务暂时异常','http_error':'模型接口返回异常','unconfigured':'尚未配置 AI','stale':'数据已更新，正在重新排队','processing':'AI 处理未完成'}

def init_queue(db):
 b=GatewayBusiness(db)
 try:
  with b.tx():
   b.c.execute('CREATE TABLE IF NOT EXISTS chat_delivery(job_id TEXT PRIMARY KEY REFERENCES ai_jobs(id), error_code TEXT, error_serial INTEGER NOT NULL DEFAULT 0, seen_version TEXT)')
   b.c.execute('CREATE TABLE IF NOT EXISTS chat_local_receipts(request_id TEXT PRIMARY KEY, text TEXT NOT NULL, recorded_at TEXT NOT NULL, reply TEXT NOT NULL)')
   b.c.execute('CREATE TABLE IF NOT EXISTS chat_receipt_threads(request_id TEXT PRIMARY KEY REFERENCES chat_local_receipts(request_id), conversation_id TEXT NOT NULL)')
   # Keep existing deliveries and historical replies. A matching captureContext
   # receipt identifies an input saved for explicit retry, not automatic dispatch.
   b.c.execute(f"""INSERT OR IGNORE INTO chat_delivery(job_id,seen_version)
     SELECT j.id,CASE WHEN j.status='succeeded' THEN j.updated_at ELSE NULL END
     FROM ai_jobs j JOIN chat_context c ON c.input_id=j.input_id
     JOIN raw_inputs r ON r.id=j.input_id
     WHERE j.scene='communicate' AND NOT (
       j.status IN ('queued','running','retry') AND COALESCE(j.last_error,'')!='approval_required'
       AND {MANUAL_RECEIPT})
     ORDER BY r.recorded_at,r.rowid""")
   # The server has acquired exclusive ownership of the database. Release
   # abandoned chat claims even when their retry is manual.
   b.c.execute("""UPDATE ai_jobs SET status='retry',lease_token=NULL,lease_until=NULL,
                  last_error='service_restarted',available_at=?,updated_at=?
                  WHERE status='running' AND scene='communicate'
                    AND input_id IN (SELECT input_id FROM chat_context)""",(now(),now()))
 finally:b.c.close()

def submit(db,p,cancelled=False):
 b=GatewayBusiness(db)
 try:
  result,_,_=b.save_input(p,queued=True,cancelled=cancelled)
  if cancelled and result.get('duplicate'):
   try:b.cancel_chat_job(result['jobId'])
   except Conflict:pass # Acknowledgement was lost and processing has already started. Never claim cancellation.
  return {'persisted':True,**result,'jobStatus':b.chat_job(result['jobId'])['status']}
 finally:b.c.close()

def local_receipt(db,request_id,text,recorded_at,reply,conversation='main'):
 b=GatewayBusiness(db)
 try:
  with b.tx():
   inserted=b.c.execute('INSERT OR IGNORE INTO chat_local_receipts VALUES(?,?,?,?)',(request_id,text,recorded_at,reply))
   if inserted.rowcount:
    b.c.execute('INSERT INTO chat_receipt_threads VALUES(?,?)',(request_id,conversation))
   else:
    thread=b.c.execute('SELECT conversation_id FROM chat_receipt_threads WHERE request_id=?',(request_id,)).fetchone()
    if (thread[0] if thread else 'main')!=conversation:raise Conflict('feedback belongs to another conversation')
 finally:b.c.close()


def conversation_list(b):
    """Return only the first line and status for other conversations.

    Preserve pending proposals even after a person has read their notice.
    The worker remains a single ordered queue across all conversations.
    """
    rows = b.rows("""
      WITH visible AS (
       SELECT COALESCE(r.conversation_id,'main') AS thread, r.recorded_at AS stamp,
         r.rowid AS serial, substr(r.text,1,62) AS caption,
         CASE WHEN (j.status IN ('succeeded','cancelled') OR a.status='pending')
          AND d.seen_version IS NOT j.updated_at THEN 1 ELSE 0 END AS unread,
         CASE WHEN a.status='pending' THEN 1 ELSE 0 END AS proposal,
         CASE WHEN j.status IN ('queued','running','retry') AND a.status IS NULL THEN 1 ELSE 0 END AS working,
         CASE WHEN d.error_code='unconfigured' THEN 1 ELSE 0 END AS setup
        FROM chat_delivery d JOIN ai_jobs j ON j.id=d.job_id
        JOIN raw_inputs r ON r.id=j.input_id
        LEFT JOIN chat_approvals a ON a.job_id=j.id
        WHERE j.status!='cancelled' OR a.status='rejected'
       UNION ALL
       SELECT COALESCE(t.conversation_id,'main'), l.recorded_at, l.rowid,
         substr(l.text,1,62),0,0,0,0 FROM chat_local_receipts l
        LEFT JOIN chat_receipt_threads t ON t.request_id=l.request_id
      ), ranked AS (
       SELECT *, row_number() OVER (PARTITION BY thread ORDER BY stamp,serial,caption) AS n FROM visible
      )
      SELECT thread AS id, MAX(CASE WHEN n=1 THEN caption END) AS title,
             MAX(stamp) AS lastAt, SUM(unread) AS unread, SUM(proposal) AS approvals,
             SUM(working) AS waiting, MAX(setup) AS setup
        FROM ranked GROUP BY thread ORDER BY lastAt DESC,thread
    """)
    # A blocked head in another conversation still affects later submissions.
    first = delivery_head(b)
    blocked = None
    if first and first['error_code'] in BLOCKING_ERRORS:
        raw = b.c.execute('SELECT conversation_id FROM raw_inputs WHERE id=?',
                          (first['input_id'],)).fetchone()
        if raw:
            blocked = raw[0] or 'main'
    return {'threads': rows, 'blockingThread': blocked}


def history(db,conversation=None):
 b=GatewayBusiness(db)
 try:
  with read_snapshot(b.c):
   return _visible_history(b,conversation)
 finally:b.c.close()


def _visible_history(b,conversation):
  # Receipts use the committed journal, never words in a generated reply.
  # Look up only this job's change categories via the reverse trace index.
  # A saved message, a proposal and a no-op have no business receipt.
  rows=b.rows("""
    SELECT j.id AS jobId,q.request_id AS requestId,r.text,r.recorded_at AS recordedAt,
           COALESCE(r.conversation_id,'main') AS conversationId, p.manifest,
           j.status,j.reply,j.updated_at AS replyVersion,j.last_error,a.status AS approval_status,
           c.refs_json,json_extract(c.context_json,'$.material') AS material_json,json_extract(c.context_json,'$.entry.trigger') AS reflectionTrigger,
           d.error_code AS errorCode,d.error_serial AS errorSerial,d.seen_version,
           CASE WHEN j.status='succeeded' THEN (
             SELECT group_concat(DISTINCT l.object_kind)
               FROM trace_edges t JOIN change_log l ON l.id=t.src_id
              WHERE t.dst_kind='decision' AND t.dst_id=j.decision_id
                AND t.src_kind='change' AND t.relation='result_of'
                AND l.operation_ref=j.id AND l.actor='ai' AND l.command='chatApply'
                AND NOT (l.object_kind='item' AND EXISTS (
                   SELECT 1 FROM items i WHERE i.id=l.object_id
                     AND json_extract(i.details_json,'$.singleActionId') IS NOT NULL))
           ) END AS applied_kinds
      FROM chat_delivery d JOIN ai_jobs j ON j.id=d.job_id
      JOIN raw_inputs r ON r.id=j.input_id JOIN chat_context c ON c.input_id=r.id
      LEFT JOIN chat_requests q ON q.job_id=j.id LEFT JOIN chat_approvals a ON a.job_id=j.id
      LEFT JOIN chat_parcels p ON p.input_id=r.id
     WHERE (j.status!='cancelled' OR a.status='rejected')
       AND (? IS NULL OR COALESCE(r.conversation_id,'main')=?) ORDER BY r.recorded_at,r.rowid
  """,(conversation,conversation))
  for r in rows:
   manifest=r.pop('manifest')
   if manifest:r['attachments']=[{k:v for k,v in item.items() if k!='sha256'} for item in json.loads(manifest)]
   kinds=r.pop('applied_kinds')
   if kinds:r['appliedKinds']=sorted(kinds.split(','))
   r['refs']=json.loads(r.pop('refs_json'));r['approval']=waiting_for_approval(r);r.pop('approval_status');r['hasReply']=r['status']=='succeeded' or r['approval'] or r['status']=='cancelled';r['unread']=r['hasReply'] and r['seen_version']!=r['replyVersion'];r.pop('seen_version');r.pop('last_error');r['error']=ERRORS.get(r['errorCode']);
   material=r.pop('material_json')
   if material:r['material']=json.loads(material)
   if r['approval']:r['reply']='请确认下方提案。'
   if r['status']=='cancelled':r['reply']='已拒绝，未修改业务数据。'
  attach(b.c,rows)
  for r in b.rows("""SELECT l.*,COALESCE(t.conversation_id,'main') AS conversationId
    FROM chat_local_receipts l LEFT JOIN chat_receipt_threads t ON t.request_id=l.request_id
    WHERE (? IS NULL OR COALESCE(t.conversation_id,'main')=?) ORDER BY l.recorded_at,l.request_id""",
    (conversation,conversation)):
   rows.append({'conversationId':r['conversationId'],'jobId':'local-'+r['request_id'],'requestId':r['request_id'],'text':r['text'],'recordedAt':r['recorded_at'],'status':'succeeded','reply':r['reply'],'unread':False,'refs':[]})
  rows.sort(key=lambda x:x['recordedAt'])
  out={'messages':rows,'revision':b.rev()}
  if conversation is not None:out.update(conversation_list(b))
  return out

def seen(db,entries):
 if not isinstance(entries,list) or len(entries)>1000:raise ValueError('invalid seen entries')
 b=GatewayBusiness(db)
 try:
  with b.tx():
   for x in entries:
    if not isinstance(x,dict) or set(x)!={'jobId','replyVersion'}:raise ValueError('invalid seen entry')
    b.c.execute('UPDATE chat_delivery SET seen_version=? WHERE job_id=? AND EXISTS(SELECT 1 FROM ai_jobs WHERE id=? AND updated_at=? AND (status IN (\'succeeded\',\'cancelled\') OR last_error=\'approval_required\'))',(x['replyVersion'],x['jobId'],x['jobId'],x['replyVersion']))
 finally:b.c.close()

def reset_errors(db):
 b=GatewayBusiness(db)
 try:
  with b.tx():
   b.c.execute("UPDATE ai_jobs SET available_at=? WHERE status IN ('queued','retry') AND COALESCE(last_error,'')!='approval_required' AND id IN (SELECT job_id FROM chat_delivery)",(now(),));b.c.execute('UPDATE chat_delivery SET error_code=NULL')
 finally:b.c.close()

def delivery_head(b):
 # A pending proposal waits outside FIFO. Never skip a blocked or delayed head.
 return b.c.execute(f"""SELECT j.*,d.error_code,a.status AS approval_status,
   CASE WHEN json_extract(c.context_json,'$.entry.type')='collaborationReflection'
        THEN 1 ELSE 0 END AS reflection
   FROM chat_delivery d JOIN ai_jobs j ON j.id=d.job_id
   JOIN chat_context c ON c.input_id=j.input_id
   LEFT JOIN chat_approvals a ON a.job_id=j.id
   WHERE j.status IN ('queued','retry','running')
     AND COALESCE(j.last_error,'')!='approval_required'
     AND NOT {MANUAL_RECEIPT}
   ORDER BY reflection,d.rowid LIMIT 1""").fetchone()

def _claim_head(b, model):
    # Re-read the head under the same write lock as the claim. A cancellation,
    # a new ordinary message or another claimant can invalidate an earlier peek.
    with b.tx():
        row = delivery_head(b)
        stamp = now()
        if not row or interpret(row, stamp).queue_wait(row, stamp):
            return None
        if model is None:
            if row['error_code'] != 'unconfigured':
                b.c.execute("""UPDATE chat_delivery SET error_code='unconfigured',
                               error_serial=error_serial+1 WHERE job_id=?""", (row['id'],))
            return None
        job = b.claim_in_tx(row['id'], 900, stamp)
        job['delivery'] = True
        job['reflection'] = bool(row['reflection'])
        return job


def _retry(b, job, exc, changed):
    # Old transport errors say nothing about the new configuration. A stale
    # business decision or invalid proposal still needs its own normal policy.
    if isinstance(exc, ConfigurationChanged) or (changed and isinstance(exc, ModelError)):
        return b.retry_attempt(job)
    code = exc.code if isinstance(exc, ModelError) else 'stale' if isinstance(exc, Conflict) else 'processing'
    if code not in ERRORS:
        code = 'processing'
    if job['reflection'] and code == 'processing':
        delay = 3600
    elif code == 'stale':
        delay = 2
    else:
        delay = min(120, 5 * 2 ** min(job['attempt'], 5))
    return b.retry_attempt(job, delay=delay, error=code)


def step(db, model=None, *, runtime=None):
    """One FIFO attempt. Standalone callers may supply a fixed test/CLI model."""
    b = GatewayBusiness(db)
    try:
        # Avoid taking a SQLite writer lock every second on an idle queue.
        row = delivery_head(b)
        stamp = now()
        if not row or interpret(row, stamp).queue_wait(row, stamp):
            return False
        lock = runtime.config_lock if runtime is not None else nullcontext()
        with lock:
            if runtime is not None:
                model = runtime.bind_model()
                generation = runtime.config_generation
            if model is None and row['error_code'] == 'unconfigured':
                return False
            job = _claim_head(b, model)
        if job is None:
            return False
        try:
            execute_claimed_chat(b, job, model, db)
        except Exception as exc:
            # Same lock order as config save: configuration, then BEGIN IMMEDIATE.
            with lock:
                changed = runtime is not None and generation != runtime.config_generation
                _retry(b, job, exc, changed)
            return False
        return True
    finally:
        b.c.close()


class Worker:
 def __init__(self,server):
  self.server=server;self.stop=threading.Event();self.wake=threading.Event();self.thread=threading.Thread(target=self.loop,daemon=True)
 def loop(self):
  while not self.stop.is_set():
   try:
    if step(self.server.db,runtime=self.server):continue
   except Exception:pass # DB remains authoritative; retry after sleep.
   self.wake.wait(1);self.wake.clear()
 def close(self):
  self.stop.set();self.wake.set();self.thread.join()
