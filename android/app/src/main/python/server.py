"""Single-device loopback service; local API token, no public deployment."""
import argparse,json,sqlite3,sys,os,secrets,threading,urllib.parse,hmac,re,hashlib
import time
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'modules'))
from gateway import GatewayBusiness, Model, init_db, run_chat, process_chat_job, ConfigurationChanged
from service import Conflict, now
import chat_parcels as parcels
from chat_queue import init_queue, submit, history, seen, reset_errors, local_receipt, Worker
from reflection import Reflections
from page_assets import render_page
from release_info import VERSION_NAME, VERSION_CODE, init_feedback, record_feedback, feedback_rows, export_feedback, channel_from_file, check_update

import mind_controls
import mind_calendar
import mind_materials
import mind_reference
import upgrade_guard

DIRECT={'createSingleAction','editItem','deleteAction','replaceActions','deleteItem','capture','editAction','complete','undoComplete','setTargetIntensity','createItem','createAction','createCalendar','editCalendar','cancelCalendar','setKnowledge','retireKnowledge','setMethod','decompose','schedule','unschedule','moveUnit','reorderPlan','suspend','resume','setItemScope','recordFeedback'}
class LocalServer(ThreadingHTTPServer):
 daemon_threads=False
 def bind_model(self):
  """Capture under config_lock. Order first dispatch against configuration publication."""
  provider,generation=self.model,self.config_generation
  if provider is None:return None
  started=False
  def send(messages,tools):
   nonlocal started
   if not started:
    with self.config_lock:
     if generation!=self.config_generation:raise ConfigurationChanged()
     started=True
   # No lock during transport. An in-flight conversation stays with its provider.
   return provider(messages,tools)
  send.assistant_protocol=getattr(provider,'assistant_protocol',None)
  return send

 def publish_config(self, config, model):
  """Caller holds config_lock. Even saving identical settings starts a new generation."""
  target=self.config_path
  if target:
   tmp=target.with_suffix('.tmp')
   fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
   with os.fdopen(fd,'w') as f:json.dump(config,f)
   os.replace(tmp,target)
  self.config_generation+=1
  self.config=config
  # If clearing old blocks fails after file replacement, don't start new
  # requests under a partially coordinated configuration. Same-value save repairs it.
  self.model=None
  self.config_error=True
  reset_errors(self.db)
  self.model=model
  self.config_error=False
  self.worker.wake.set()

 def server_close(self):
  try:
   if getattr(self,'reflections',None):self.reflections.close()
   if getattr(self,'worker',None):self.worker.close()
   super().server_close()
  finally:
   if getattr(self,'owner_lock',None):self.owner_lock.close();self.owner_lock=None

def lock_database(db):
 f=open(str(Path(db).resolve())+'.server.lock','a+b')
 try:
  if os.name=='nt':
   import msvcrt
   f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
  else:
   import fcntl
   fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
  return f
 except BaseException:
  f.close();raise

MAX_REQUEST_BYTES = 200_000


class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass # never log local token, prompt or key
 def reply(self,status,body):
  data = json.dumps(body, ensure_ascii=False).encode()
  self.send_response(status)
  self.send_header('Content-Type', 'application/json; charset=utf-8')
  self.finish_reply(data)

 def finish_reply(self, data):
  self.send_header('Cache-Control', 'no-store')
  self.send_header('Content-Length', str(len(data)))
  try:
   self.end_headers()
   self.wfile.write(data)
  except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
   # A closed page can cancel reads and lose receipts. Never run the request
   # again from here. Mutations reconcile via the existing operation ID.
   self.close_connection = True

 def authorized(self):return hmac.compare_digest(self.headers.get('X-Weibu-Session',''),self.server.token)

 def reject_post(self, status, body):
  """Reply first. Closing with unread bytes can discard the response on Windows."""
  self.close_connection = True
  self.reply(status, body)
  # Discard a bounded amount. Never parse a rejected body or wait for a long upload.
  try:
   length = int(self.headers.get('Content-Length', '0'))
  except ValueError:
   return
  remaining = min(max(0, length), 256 * 1024)
  deadline = time.monotonic() + 0.25
  try:
   while remaining:
    timeout = deadline - time.monotonic()
    if timeout <= 0:
     break
    self.connection.settimeout(timeout)
    chunk = self.rfile.read1(min(remaining, 16 * 1024))
    if not chunk:
     break
    remaining -= len(chunk)
  except OSError:
   pass  # Timeout or client disconnected after receiving the error.

 def do_GET(self):
  u=urllib.parse.urlsplit(self.path)
  if u.path=='/':
   t=urllib.parse.parse_qs(u.query).get('session',[''])[0]
   if not hmac.compare_digest(t,self.server.token):return self.reply(403,{'error':'local session required'})
   # Android supplies a prebuilt page and has no loose JS source files.
   if self.server.html_path is not None:
    page=self.server.html_path.read_bytes()
   else:
    page=render_page(ROOT)
   data=page.replace(b'__WEIBU_SESSION__',self.server.token.encode())
   self.send_response(200)
   self.send_header('Content-Type', 'text/html; charset=utf-8')
   self.send_header('Referrer-Policy', 'no-referrer')
   self.send_header('Content-Security-Policy',
                    "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; "
                    "style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-src 'none'; "
                    "frame-ancestors 'none'; base-uri 'none'")
   self.finish_reply(data)
   return
  if not self.authorized():return self.reply(403,{'error':'local session required'})
  if u.path=='/api/state':
   b=GatewayBusiness(self.server.db)
   try:self.reply(200,b.projection())
   finally:b.c.close()
  elif u.path=='/api/growth-week':
   from growth import recorded_week
   params=urllib.parse.parse_qs(u.query,keep_blank_values=True)
   if set(params)!={'end'} or len(params['end'])!=1 or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',params['end'][0]):
    return self.reply(400,{'error':'invalid week'})
   b=GatewayBusiness(self.server.db)
   try:
    try:result=recorded_week(b,params['end'][0])
    except (ValueError,KeyError,TypeError):return self.reply(400,{'error':'unavailable week'})
    self.reply(200,result)
   finally:b.c.close()
  elif u.path=='/api/reflections':self.reply(200,self.server.reflections.status())
  elif u.path=='/api/command-status':
   op=urllib.parse.parse_qs(u.query).get('opId',[''])[0]
   if not op or len(op)>200:return self.reply(400,{'error':'invalid opId'})
   b=GatewayBusiness(self.server.db)
   try:
    with b.tx():
     committed=bool(b.c.execute("SELECT 1 FROM command_receipts WHERE op_id=? AND actor='user'",(op,)).fetchone());state=b.projection()
    self.reply(200,{'committed':committed,'state':state})
   finally:b.c.close()
  elif u.path in ('/api/chat-history','/api/approvals'):
   key=self.headers.get('X-Weibu-Conversation')
   if key is not None:
    try:key=parcels.conversation_id({'conversationId':urllib.parse.unquote(key,errors='strict')})
    except ValueError:return self.reply(400,{'error':'invalid conversation'})
   if u.path=='/api/chat-history':return self.reply(200,history(self.server.db,key))
   b=GatewayBusiness(self.server.db)
   try:self.reply(200,{'approvals':b.pending_approvals(key)})
   finally:b.c.close()
  elif u.path=='/api/chat-jobs':
   b=GatewayBusiness(self.server.db)
   try:self.reply(200,{'jobs':b.pending_chat_jobs(),'configured':bool(self.server.model)})
   finally:b.c.close()
  elif u.path=='/api/ai-permissions':
   b=GatewayBusiness(self.server.db)
   try:self.reply(200,b.permission_state())
   finally:b.c.close()
  elif u.path=='/api/product-feedback':self.reply(200,{'records':feedback_rows(self.server.db)})
  elif u.path=='/api/product-feedback-export':self.reply(200,export_feedback(self.server.db))
  elif u.path=='/api/version':
   result={**self.server.version,'channelConfigured':bool(self.server.release_channel)}
   if self.server.updates:
    result['update']=self.server.updates.state()
    result['backup']=(self.server.db.parent/'upgrade'/upgrade_guard.SNAPSHOT).is_file()
   self.reply(200,result)
  elif u.path=='/api/model-config':
   with self.server.config_lock:
    c=self.server.config
    status={'configured':bool(self.server.model),'endpoint':c.get('endpoint',''),'model':c.get('model',''),'configError':self.server.config_error}
   self.reply(200,status)
  else:self.reply(404,{'error':'not found'})
 def do_POST(self):
  if not self.authorized() or self.headers.get('Origin') not in (None,'http://'+self.headers.get('Host','')) or not self.headers.get('Content-Type','').startswith('application/json'):
   return self.reject_post(403, {'error': 'local authenticated JSON only'})
  b=None
  try:
   n=int(self.headers.get('Content-Length','0'))
   parcel=self.path in ('/api/chat-parcel','/api/chat-parcel-cancel')
   limit=mind_materials.REQUEST_LIMIT if self.path=='/api/material' else parcels.MAX_BODY if parcel else MAX_REQUEST_BYTES
   if n > limit:
    return self.reject_post(400, {'ok': False, 'error': '请求内容过长，请缩短后再试。'})
   if n <= 0:
    raise ValueError('invalid request size')
   p=json.loads(self.rfile.read(n))
   if not isinstance(p,dict):
    raise ValueError('JSON object required')
   if parcel:
    if not p.get('attachments') or len(json.dumps({k:v for k,v in p.items() if k!='attachments'},ensure_ascii=False,separators=(',',':')).encode())>MAX_REQUEST_BYTES:
     return self.reply(400,{'ok':False,'error':'请检查附件和引用大小。'})
   elif 'attachments' in p:
    return self.reply(400,{'ok':False,'error':'此入口不接收附件。'})
   if self.path=='/api/material':
    return self.reply(200,{'ok':True,**mind_materials.extract(p,self.server)})
   if self.path=='/api/product-feedback':return self.reply(200,{'ok':True,'record':record_feedback(self.server.db,p,self.server.version)})
   if self.path=='/api/version-check':
    if p:raise ValueError('invalid version request')
    if self.server.updates:return self.reply(200,self.server.updates.action({'action':'check'}))
    return self.reply(200,check_update(self.server.version,self.server.release_channel))
   if self.path=='/api/update':
    if not self.server.updates:return self.reply(403,{'error':'disabled'})
    try:return self.reply(200,self.server.updates.action(p))
    except OSError:return self.reply(503,{'error':'无法保存更新设置'})
   if self.path=='/api/mind-reference':
    b=GatewayBusiness(self.server.db)
    return self.reply(200,{'ok':True,'estimate':mind_reference.detail(b,p)})
   if self.path=='/api/mind-controls':
    b=GatewayBusiness(self.server.db)
    result=mind_controls.save(b,p)
    return self.reply(200,{'ok':True,**result,'state':b.projection()})
   if self.path=='/api/ai-permissions':
    if set(p)!={'permissions','expectedRevision'}:raise ValueError('invalid permission update')
    b=GatewayBusiness(self.server.db);return self.reply(200,{'ok':True,**b.set_permissions(p['permissions'],p['expectedRevision'])})
   if self.path in ('/api/model-config','/api/model-test'):
    if set(p)!={'endpoint','model','key'} or not all(isinstance(v,str) for v in p.values()):raise ValueError('invalid config')
    try:
     with self.server.config_lock:
      if not p['key']:p['key']=self.server.config.get('key','') if p['endpoint']==self.server.config.get('endpoint') and p['model']==self.server.config.get('model') else ''
      model=Model(**p)
      if self.path=='/api/model-config':self.server.publish_config(p,model)
    except (OSError,sqlite3.Error):
     return self.reply(500,{'error':'配置保存未完成，请重新保存后再试。'})
    if self.path=='/api/model-test':return self.reply(200,model.probe())
    return self.reply(200,{'ok':True,'configured':True})
   if self.path=='/api/reflections':
    if set(p)-{'conversationId'}:raise ValueError('invalid reflection request')
    job=self.server.reflections.request(manual=True,conversation=parcels.conversation_id(p))
    # A pending manual or scheduled reflection belongs to the conversation
    # in which it started. Opening it elsewhere must not enqueue a duplicate.
    b=GatewayBusiness(self.server.db)
    room=b.chat_job(job)['conversation_id'] or 'main'
    return self.reply(200,{'jobId':job,'conversationId':room})
   if self.path=='/api/chat-seen':
    seen(self.server.db,p['entries']);return self.reply(200,{'ok':True})
   if self.path=='/api/chat-jobs':
    if set(p)!={'id','action'} or p['action'] not in ('retry','cancel'):raise ValueError('invalid job action')
    if p['action']=='cancel':
     b=GatewayBusiness(self.server.db);return self.reply(200,b.cancel_chat_job(p['id']))
    with self.server.config_lock:model=self.server.bind_model()
    return self.reply(200,process_chat_job(self.server.db,p['id'],model))
   if self.path=='/api/approvals':
    if set(p)!={'id','accept','expectedRevision'}:raise ValueError('invalid approval')
    b=GatewayBusiness(self.server.db);return self.reply(200,b.resolve_approval(p['id'],p['accept'],p['expectedRevision']))
   if parcel or self.path in ('/api/chat','/api/chat-submit','/api/chat-cancel-outbox'):
    if self.path in ('/api/chat-cancel-outbox','/api/chat-parcel-cancel'):
     out=submit(self.server.db,p,cancelled=True);self.server.worker.wake.set();return self.reply(200,out)
    # Explicit product feedback is an independent local data domain, not an AI task.
    text=p.get('text');ctx=p.get('context') or {};entry=ctx.get('entry') or {} if isinstance(ctx,dict) else {}
    if isinstance(text,str) and (re.match(r'^\s*(?:关于微步[，,]\s*我想反馈|关于微步[，,]\s*反馈|微步使用建议|微步产品反馈)\s*[：:]?',text) or isinstance(entry,dict) and entry.get('type')=='product_feedback'):
     if parcel:return self.reply(400,{'ok':False,'error':'使用建议只保存文字，请先移除附件。'})
     conversation=parcels.conversation_id(p)
     # Keep exact original wording, including prefix; stable request ID makes retry safe.
     if not text.strip() or len(text)>16000:raise ValueError('invalid feedback text')
     request_id=p.get('requestId') or secrets.token_urlsafe(24)
     if not isinstance(request_id,str) or len(request_id)>200:raise ValueError('invalid feedback request ID')
     ident='chat-'+hashlib.sha256(request_id.encode()).hexdigest()
     record=record_feedback(self.server.db,{'id':ident,'text':text},self.server.version)
     reply='已保存为微步使用建议，可在设置中查看和导出。未创建待办或个人认知。'
     if self.path=='/api/chat-submit':local_receipt(self.server.db,request_id,text,record['created_at'],reply,conversation)
     return self.reply(200,{'text':reply,'persisted':True,'productFeedback':record,'committedCommandCount':0,'pending':False,'approvalRequired':False})
    if parcel or self.path=='/api/chat-submit':
     out=submit(self.server.db,p);self.server.worker.wake.set();return self.reply(200,{**out,'configured':bool(self.server.model)})
    with self.server.config_lock:model=self.server.bind_model()
    return self.reply(200,run_chat(self.server.db,p,model))
   if self.path!='/api/command':return self.reply(404,{'error':'not found'})
   k=p.pop('type');op=p.pop('opId');rev=p.pop('expectedRevision');b=GatewayBusiness(self.server.db)
   if b.c.execute('SELECT 1 FROM chat_requests WHERE request_id=?',(op,)).fetchone() and k!='captureContext':raise Conflict('request ID already used for chat')
   if k=='setPlanningIntensity':k='setTargetIntensity';p={'intensity':{'low':'relaxed','medium':'balanced','high':'ambitious'}[p['intensity']]}
   if k=='captureContext':r,_,_=b.save_input({**p,'expectedRevision':rev,'requestId':op})
   else:
    if k not in DIRECT:raise ValueError('command not enabled')
    if k in ('createCalendar','editCalendar'):p=mind_calendar.manual_interval(p)
    r=b.command(k,p,op,rev)
   self.reply(200,{'ok':True,**r,'state':b.projection()})
  except mind_materials.MaterialError as e:self.reply(400,{'ok':False,'error':str(e)})
  except Conflict as e:self.reply(409,{'ok':False,'error':str(e)})
  except (ValueError,KeyError,TypeError,AssertionError,sqlite3.IntegrityError):self.reply(400,{'ok':False,'error':'输入或业务提案未通过校验'})
  except RuntimeError:self.reply(502,{'ok':False,'error':'AI 处理未完成，已接收的原话保留在数据库；请勿盲目重复提交'})
  finally:
   if b:b.c.close()
# Browsers reject these ports even on loopback. Some hosts allocate ephemeral
# ports in the low thousands (observed ERR_UNSAFE_PORT on 2049).
_BROWSER_BLOCKED_PORTS = {
 1719, 1720, 1723, 2049, 3659, 4045, 5060, 5061, 6000, 6566,
 *range(6665, 6670), 6697, 10080,
}


def _bind_loopback(port):
 """Only retry OS-selected ports, before ownership or workers are attached."""
 for _ in range(8):
  server = LocalServer(('127.0.0.1', port), Handler)
  if port or (server.server_port >= 1024 and server.server_port not in _BROWSER_BLOCKED_PORTS):
   return server
  server.server_close()
 raise OSError('No browser-compatible loopback port allocated')


def _setup_database(db):
 init_db(db);init_feedback(db);init_queue(db)

def make_server(db,port=0,model=None,config_path=None,html_path=None,version_name=VERSION_NAME,version_code=VERSION_CODE,release_channel='',*,android_fresh=None,updates=None):
 owner=lock_database(db)
 try:
  if android_fresh is None:
   _setup_database(db)
  else:
   upgrade_guard.initialize(db,int(version_code),_setup_database,fresh=android_fresh)
  s=_bind_loopback(port);s.owner_lock=owner
 except BaseException:
  owner.close();raise
 s.db=Path(db).resolve();s.token=secrets.token_urlsafe(32);s.config_lock=threading.Lock();s.config_generation=0;s.config_path=Path(config_path) if config_path else None;s.config={};s.config_error=False;s.model=model;s.html_path=Path(html_path) if html_path else None
 s.version={'versionName':version_name,'versionCode':int(version_code)};s.release_channel=release_channel or ''
 s.updates=updates
 if s.config_path and s.config_path.exists():
  try:
   c=json.loads(s.config_path.read_text());m=Model(**c);s.config=c;s.model=m
  except (OSError,ValueError,TypeError,KeyError,AttributeError):
   # A bad optional model configuration must not prevent local task management.
   s.config={};s.model=None;s.config_error=True
 s.reflections=Reflections(s);s.worker=Worker(s);s.worker.thread.start();return s
_android_server=None

def install_candidate():
 if _android_server and _android_server.updates:
  info=_android_server.updates.install_info()
  if info:return json.dumps(info)
 return ''

def start_local(db,config_path,html_path,version_name=VERSION_NAME,version_code=VERSION_CODE,channel_path=None,
                fresh=False,certificate='',sdk=0,cache_dir=None):
 global _android_server
 if _android_server is None:
  channel=channel_from_file(channel_path) if certificate and channel_path else ''
  updates=None
  if channel and cache_dir:
   from app_update import Updates, FEED
   if channel==FEED:
    updates=Updates(channel,int(version_code),certificate,int(sdk),Path(db).parent,Path(cache_dir))
   else:channel=''
  _android_server=make_server(db,config_path=config_path,html_path=html_path,version_name=version_name,
                             version_code=version_code,release_channel=channel,android_fresh=bool(fresh),updates=updates)
  threading.Thread(target=_android_server.serve_forever,daemon=True).start()
  _android_server.reflections.start()
 s=_android_server;return 'http://127.0.0.1:%d/?session=%s'%(s.server_port,s.token)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--db',required=True);p.add_argument('--port',type=int,default=8765);p.add_argument('--config');a=p.parse_args();s=make_server(a.db,a.port,config_path=a.config);print('http://127.0.0.1:%d/?session=%s'%(s.server_port,s.token),flush=True);s.reflections.start();s.serve_forever()
