"""Durable local chat queue. A single worker processes captured input in FIFO order."""
import json, threading
from contextlib import nullcontext
from gateway import MANUAL_RECEIPT, ConfigurationChanged, GatewayBusiness, ModelError, execute_claimed_chat
from chat_state import interpret, waiting_for_approval
from service import now, Conflict

ERRORS={'auth':'API 认证或权限失败','not_found':'接口或模型不存在','rate_limit':'模型额度或速率受限','redirect':'API 地址发生重定向','request_rejected':'模型拒绝请求','tls':'TLS 连接失败','response_format':'模型响应格式不兼容','timeout':'模型响应超时','dns':'无法解析模型地址','network':'无法连接模型服务','provider_error':'模型服务暂时异常','http_error':'模型接口返回异常','unconfigured':'尚未配置 AI','stale':'数据已更新，正在重新排队','processing':'AI 处理未完成'}

def init_queue(db):
 b=GatewayBusiness(db)
 try:
  with b.tx():
   b.c.execute('CREATE TABLE IF NOT EXISTS chat_delivery(job_id TEXT PRIMARY KEY REFERENCES ai_jobs(id), error_code TEXT, error_serial INTEGER NOT NULL DEFAULT 0, seen_version TEXT)')
   b.c.execute('CREATE TABLE IF NOT EXISTS chat_local_receipts(request_id TEXT PRIMARY KEY, text TEXT NOT NULL, recorded_at TEXT NOT NULL, reply TEXT NOT NULL)')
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

def local_receipt(db,request_id,text,recorded_at,reply):
 b=GatewayBusiness(db)
 try:b.c.execute('INSERT OR IGNORE INTO chat_local_receipts VALUES(?,?,?,?)',(request_id,text,recorded_at,reply))
 finally:b.c.close()

def history(db):
 b=GatewayBusiness(db)
 try:
  # Receipts use the committed journal, never words in a generated reply.
  # Look up only this job's change categories via the reverse trace index.
  # A saved message, a proposal and a no-op have no business receipt.
  rows=b.rows("""
    SELECT j.id AS jobId,q.request_id AS requestId,r.text,r.recorded_at AS recordedAt,
           j.status,j.reply,j.updated_at AS replyVersion,j.last_error,a.status AS approval_status,
           c.refs_json,json_extract(c.context_json,'$.entry.trigger') AS reflectionTrigger,
           d.error_code AS errorCode,d.error_serial AS errorSerial,d.seen_version,
           CASE WHEN j.status='succeeded' THEN (
             SELECT group_concat(DISTINCT l.object_kind)
               FROM trace_edges t JOIN change_log l ON l.id=t.src_id
              WHERE t.dst_kind='decision' AND t.dst_id=j.decision_id
                AND t.src_kind='change' AND t.relation='result_of'
                AND l.operation_ref=j.id AND l.actor='ai' AND l.command='chatApply'
           ) END AS applied_kinds
      FROM chat_delivery d JOIN ai_jobs j ON j.id=d.job_id
      JOIN raw_inputs r ON r.id=j.input_id JOIN chat_context c ON c.input_id=r.id
      LEFT JOIN chat_requests q ON q.job_id=j.id LEFT JOIN chat_approvals a ON a.job_id=j.id
     WHERE j.status!='cancelled' OR a.status='rejected' ORDER BY r.recorded_at,r.rowid
  """)
  for r in rows:
   kinds=r.pop('applied_kinds')
   if kinds:r['appliedKinds']=sorted(kinds.split(','))
   r['refs']=json.loads(r.pop('refs_json'));r['approval']=waiting_for_approval(r);r.pop('approval_status');r['hasReply']=r['status']=='succeeded' or r['approval'] or r['status']=='cancelled';r['unread']=r['hasReply'] and r['seen_version']!=r['replyVersion'];r.pop('seen_version');r.pop('last_error');r['error']=ERRORS.get(r['errorCode']);
   if r['approval']:r['reply']='请确认下方提案。'
   if r['status']=='cancelled':r['reply']='已拒绝，未修改业务数据。'
  for r in b.rows('SELECT * FROM chat_local_receipts ORDER BY recorded_at,request_id'):
   rows.append({'jobId':'local-'+r['request_id'],'requestId':r['request_id'],'text':r['text'],'recordedAt':r['recorded_at'],'status':'succeeded','reply':r['reply'],'unread':False,'refs':[]})
  rows.sort(key=lambda x:x['recordedAt'])
  return {'messages':rows,'revision':b.rev()}
 finally:b.c.close()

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
