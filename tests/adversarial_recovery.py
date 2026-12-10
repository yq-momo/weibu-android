"""Independent black-box UI fault injection. Usage: python regression.py /path/to/source /path/to/evidence"""
import http.client, urllib.parse
import sys, json, shutil, sqlite3, threading, tempfile, time, os, traceback, subprocess, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(sys.argv[1]).resolve(); OUT=Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db
from server import make_server
from service import uid
results=[]; events=[]
def record(case,ok,**detail):
 r=dict(case=case,status='PASS' if ok else 'FAIL',**detail);results.append(r);print(json.dumps(r,ensure_ascii=False),flush=True)
def query(sql,args=()):
 with sqlite3.connect(db) as c: c.row_factory=sqlite3.Row;return [dict(r) for r in c.execute(sql,args)]
def action():return query('select title,status,note from actions where id=?',(aid,))[0]
def executions():return query('select kind,actor from execution_events where action_id=? order by occurred_at',(aid,))
def raw(text):return query('select id,text from raw_inputs where text=?',(text,))
def jobs(text):return query('select j.status,j.attempt,j.lease_until,j.last_error from ai_jobs j join raw_inputs r on r.id=j.input_id where r.text=?',(text,))
def shot(p,name):p.screenshot(path=str(OUT/(name+'.png')))
def wait_for(f,timeout=5):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  if f():return True
  time.sleep(.05)
 return False
with tempfile.TemporaryDirectory() as tmp:
 db=Path(tmp)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db);init_db(db);b=GatewayBusiness(db)
 def cmd(k,p):return b.command(k,p,uid(),b.rev())
 i=cmd('createItem',{'title':'对抗测试：复习化学'})['itemId'];aid=cmd('createAction',{'itemId':i,'title':'做结构化学作业','minutes':25})['actionId'];cmd('schedule',{'day':b.today(),'actionIds':[aid],'baseline':True});b.c.close()
 entered=threading.Event(); release=threading.Event()
 def model(msgs,tools):
  entered.set();release.wait(15)
  return {'content':None,'tool_calls':[{'id':'tc','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':[{'type':'createItem','payload':{'title':'停止后仍创建的事项'}}],'reason':'模拟延迟模型','reply':'已创建事项'})}}]}
 s=make_server(db,model=None);threading.Thread(target=s.serve_forever,daemon=True).start()
 def url():return f'https://weibu.test/?session={s.token}'
 def forward(req):
  u=urllib.parse.urlsplit(req.url); path=u.path+('?' + u.query if u.query else '');c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=25);c.request(req.method,path,body=req.post_data.encode('utf-8') if req.post_data else None,headers={'Content-Type':'application/json','X-Weibu-Session':s.token});r=c.getresponse();result=(r.status,r.read(),r.getheader('Content-Type'));c.close();return result
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);ctx=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);p=ctx.new_page();p.set_default_timeout(5000)
  fault={"offline":False,"drop":False,"async_chat":False,"drop_receipt":False}; pending=[]
  def bridge(path,method,body):
   from types import SimpleNamespace
   req=SimpleNamespace(url='http://127.0.0.1'+path,method=method,post_data=body)
   if fault['drop_receipt'] and path.startswith('/api/command-status'):return {'error':'receipt unavailable'}
   if fault['offline']:return {'error':'simulated network disconnected'}
   if path=='/api/chat' and fault['async_chat']:
    def worker():
     try:pending.append(forward(req))
     except Exception as e:pending.append(str(e))
    threading.Thread(target=worker,daemon=True).start();return {'held':True}
   status,data,ctype=forward(req);events.append({'method':method,'path':path,'status':status})
   if path=='/api/command' and fault['drop']:
    fault['drop']=False;events.append({'fault':'drop after server response','status':status});return {'error':'simulated lost response'}
   return {'status':status,'body':data.decode()}
  def prepare(p):p.expose_function('testHttp',bridge)
  prepare(p)
  def attach(p):
   p.on('pageerror',lambda e:events.append({'pageerror':str(e)}));p.on('response',lambda r:events.append({'method':r.request.method,'path':r.url.split('/api/')[-1],'status':r.status}) if '/api/' in r.url else None)
  attach(p)
  def load(p):
   from types import SimpleNamespace
   status,data,_=forward(SimpleNamespace(url=url(),method='GET',post_data=None));assert status==200
   html=data.decode().replace('<head>','<head><script>window.WeibuPendingChat={put(id,value){let o=JSON.parse(window.name||"{}");o[id]=value;window.name=JSON.stringify(o);return true},remove(id){let o=JSON.parse(window.name||"{}");delete o[id];window.name=JSON.stringify(o);return true},list(){return JSON.stringify(Object.values(JSON.parse(window.name||"{}")))}};window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);if(r.error)throw Error(r.error);if(r.held)return new Promise((resolve,reject)=>{if(opts.signal?.aborted)reject(new DOMException("Aborted","AbortError"));else opts.signal?.addEventListener("abort",()=>reject(new DOMException("Aborted","AbortError")),{once:true})});return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace("new URL(typeof input==='string'?input:input.url??String(input),location.href)","new URL(typeof input==='string'?input:input.url??String(input),'http://127.0.0.1')").replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
   p.goto('about:blank');p.set_content(html,wait_until='load');p.locator(f'[data-check="{aid}"]').wait_for()
  check=lambda p:p.locator(f'[data-check="{aid}"]')
  def pressed(p,v):p.wait_for_function('(a)=>document.querySelector(`[data-check="${a[0]}"]`)?.getAttribute("aria-pressed")===a[1]',arg=[aid,str(v).lower()])
  def case(name,fn):
   try:fn()
   except Exception as e:
    results.append(dict(case=name,status='ERROR',error=str(e),trace=traceback.format_exc()));print(name,'ERROR',str(e),flush=True)
    try:shot(p,name+'-error')
    except:pass
  load(p);shot(p,'00-initial')
  def repeat():
   # Two clicks in same event loop, both intended as completion, not undo.
   check(p).evaluate('(b)=>{b.click();b.click()}');pressed(p,True);p.wait_for_timeout(250);e=executions();record('A01-rapid-double-click',action()['status']=='completed' and len(e)==1,db=action(),events=e);shot(p,'A01')
   check(p).click();pressed(p,False);load(p);pressed(p,False);record('A02-undo-reload',action()['status']=='pending',db=action(),events=executions());shot(p,'A02')
  case('repeat',repeat)
  def offline():
   fault["offline"]=True;check(p).click();p.wait_for_timeout(450);shot(p,'A03-offline');state=action();shown=check(p).get_attribute('aria-pressed');fault["offline"]=False;record('A03-offline-completion',state['status']=='pending' and shown=='false',db=state,ui=shown);check(p).click();pressed(p,True);check(p).click();pressed(p,False)
  case('offline',offline)
  def lost():
   # Deliver command to real server, then lose its response at browser boundary.
   before_events=len(executions());fault["drop"]=True;check(p).click();p.wait_for_timeout(500);shot(p,'A04-lost-response');state=action();shown=check(p).get_attribute('aria-pressed');record('A04-committed-but-stale-ui',state['status']=='pending' or shown=='true',db=state,ui=shown,toast=p.locator('#toast').inner_text());pressed(p,True);check(p).click();pressed(p,False);before_events=len(executions());fault['drop']=True;fault['drop_receipt']=True;check(p).click();p.wait_for_timeout(350);fault['drop_receipt']=False;check(p).click();pressed(p,True);e=executions();record('A05-retry-idempotent',action()['status']=='completed' and len(e)==before_events+1,db=action(),events=e);check(p).click();pressed(p,False)
  case('lost',lost)
  def concurrency():
   q=ctx.new_page();prepare(q);attach(q);load(q);load(p);p.locator(f'[data-edit="{aid}"]').dblclick();p.locator('#editTitle').fill('旧窗口的标题');q.locator(f'[data-edit="{aid}"]').dblclick();q.locator('#editTitle').fill('新窗口的标题');q.locator('#saveEdit').click();q.wait_for_timeout(400);assert action()['title']=='新窗口的标题',action();p.locator('#saveEdit').click();p.wait_for_timeout(350);shot(p,'A06-stale-edit');record('A06-concurrent-edit',action()['title']=='新窗口的标题' and p.locator('#editTitle').input_value()=='旧窗口的标题',db=action(),warning=p.locator('#editWarning').inner_text());q.close();load(p)
  case('concurrency',concurrency)
  def offlinechat():
   p.locator('#fab').click();p.locator('#input').fill('断网原话绝不能丢');fault["offline"]=True;p.locator('#send').click();p.wait_for_timeout(500);shot(p,'A07-offline-chat');before=raw('断网原话绝不能丢');ui=p.locator('#messages').inner_text();fault["offline"]=False;load(p);p.locator('#fab').click();p.wait_for_timeout(350);after=p.locator('#messages').inner_text();draft=p.locator('#input').input_value();shot(p,'A07-after-reload');p.get_by_role('button',name='核对并重试此次提交').click();p.wait_for_timeout(700);assert len(raw('断网原话绝不能丢'))==1;p.wait_for_timeout(250);load(p);p.locator('#fab').click();p.wait_for_timeout(200);record('A07-offline-chat-reload',not before and '断网原话绝不能丢' in after and len(raw('断网原话绝不能丢'))==1 and p.get_by_role('button',name='核对并重试此次提交').count()==0,db=raw('断网原话绝不能丢'),ui_before=ui,ui_after=after,draft=draft);load(p)
  case('offlinechat',offlinechat)
  def stop():
   s.model=model;fault["async_chat"]=True;p.locator('#fab').click();p.locator('#input').fill('请新建一个停止测试事项');p.locator('#send').click();p.wait_for_timeout(350);assert wait_for(entered.is_set), 'model not entered';p.locator('#send').click();p.wait_for_timeout(150);shot(p,'A08-stop');before=p.locator('#messages').inner_text();p.get_by_role('button',name='取消本次处理').click();p.wait_for_timeout(250);assert jobs('请新建一个停止测试事项')[0]['status']=='cancelled';release.set();fault["async_chat"]=False;assert wait_for(lambda:bool(jobs('请新建一个停止测试事项')) and jobs('请新建一个停止测试事项')[0]['status']!='running'),jobs('请新建一个停止测试事项');p.wait_for_timeout(400);shot(p,'A08-late-commit');record('A08-stop-late-commit',not bool(query("select id from items where title='停止后仍创建的事项'")),classification='explicit cancel after stop waiting; no late commit',ui=before,db=jobs('请新建一个停止测试事项'),items=query("select title,status from items where title='停止后仍创建的事项'"));load(p)
  case('stop',stop)
  def stale_ai():
   entered.clear();release.clear();s.model=model;fault['async_chat']=True;p.locator('#fab').click();p.locator('#input').fill('根据旧数据拟定下一步');p.locator('#send').click();p.wait_for_timeout(350);assert wait_for(entered.is_set)
   # A second real browser page records a user completion while AI is running.
   q=ctx.new_page();prepare(q);load(q);check(q).click();pressed(q,True);count=len(query("select id from items where title='停止后仍创建的事项'"));release.set();fault['async_chat']=False;assert wait_for(lambda:jobs('根据旧数据拟定下一步')[0]['status']!='running');shot(q,'A10-user-newer-fact');j=jobs('根据旧数据拟定下一步');record('A10-stale-AI-versus-user',j[0]['status']=='retry' and action()['status']=='completed' and len(query("select id from items where title='停止后仍创建的事项'"))==count,db=action(),job=j);check(q).click();pressed(q,False);q.close();load(p)
  case('stale_ai',stale_ai)
  # Restart loopback service, preserving DB file and starting with no model.
  s.shutdown();s.server_close();s=make_server(db,model=None);threading.Thread(target=s.serve_forever,daemon=True).start()
  def restart():
   load(p);shot(p,'A09-restart');record('A09-server-restart',action()['title']=='新窗口的标题' and action()['status']=='pending' and query('pragma integrity_check')==[{'integrity_check':'ok'}] and not query('pragma foreign_key_check'),db=action(),integrity=query('pragma integrity_check'),foreign_keys=query('pragma foreign_key_check')); ev=query('select id,kind,reverses_event_id from execution_events where action_id=? order by occurred_at',(aid,)); links=query('select u.status,m.active,u.day from plan_units u join plan_unit_actions m on m.unit_id=u.id where m.action_id=?',(aid,)); undo=[x for x in ev if x['kind']=='undone']; completed={x['id'] for x in ev if x['kind']=='completed'}; record('A11-historical-undo-linkage',len(undo)==len(completed) and len({x['reverses_event_id'] for x in undo})==len(undo) and all(x['reverses_event_id'] in completed for x in undo) and sum(x['active']==1 and x['status']=='scheduled' for x in links)==1,events=ev,plan_memberships=links)
  case('restart',restart)
  browser.close();s.shutdown();s.server_close()
 (OUT/'results.json').write_text(json.dumps({'source':str(ROOT),'results':results,'http':events},ensure_ascii=False,indent=2))
 print('FINISHED',len(results),flush=True)
 sys.exit(1 if any(r["status"]!="PASS" for r in results) else 0)
