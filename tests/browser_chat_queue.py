"""Browser FIFO smoke: real Chromium, bridged loopback HTTP, native outbox test double."""
import sys, json, threading, time, tempfile, shutil, http.client, os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from server import make_server
from gateway import GatewayBusiness
from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as d:
 db=Path(d)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db)
 started=threading.Event();release=threading.Event();calls=[]
 def model(msgs,tools):
  calls.append(msgs);started.set();release.wait(15)
  return {'content':None,'tool_calls':[{'id':'t','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':[],'reason':'test','reply':'收到回复'+str(len(calls))})}}]}
 s=make_server(db,model=model);threading.Thread(target=s.serve_forever,daemon=True).start();out=Path(sys.argv[1] if len(sys.argv)>1 else d);out.mkdir(parents=True,exist_ok=True)
 def http_request(path,method='GET',body=None):
  c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=8);c.request(method,path,body=body.encode() if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':s.token});r=c.getresponse();v=(r.status,r.read().decode());c.close();return v
 fault={'offline':False};store={};requests=[]
 def bridge(path,method,body):
  if fault['offline']:return {'error':'offline'}
  status,data=http_request(path,method,body);requests.append((path,status));return {'status':status,'body':data}
 def q(sql):
  b=GatewayBusiness(db)
  try:return b.rows(sql)
  finally:b.c.close()
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);p=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);p.set_default_timeout(6000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.expose_function('testHttp',bridge)
   def page_html():
    _,html=http_request('/?session='+s.token);html=html.replace('<head>','<head><script>window.WeibuPendingChat={put(id,value){let o=JSON.parse(window.name||"{}");o[id]=value;window.name=JSON.stringify(o);return true},remove(id){let o=JSON.parse(window.name||"{}");delete o[id];window.name=JSON.stringify(o);return true},list(){return JSON.stringify(Object.values(JSON.parse(window.name||"{}")))}};window.fetch=async(input,opts={})=>{let path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);if(r.error)throw Error(r.error);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace("new URL(typeof input==='string'?input:input.url??String(input),location.href)","new URL(typeof input==='string'?input:input.url??String(input),'http://127.0.0.1')").replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')");return html
   def load():
    p.goto('about:blank');p.set_content(page_html(),wait_until='load');p.wait_for_function('window.WeibuQueueUI!==undefined');p.wait_for_timeout(250)
   def send(t):p.locator('#input').fill(t);p.locator('#send').click()
   load();p.locator('#fab').click();send('第一条原话');p.locator('[aria-label="正在处理"]').wait_for(timeout=8000);assert started.is_set();assert p.get_by_role('button',name='取消发送').count()==0;assert p.locator('#send').get_attribute('aria-label')=='发送';send('第二条原话');p.get_by_role('button',name='取消发送').wait_for();send('第三条取消');p.wait_for_timeout(300);assert len(q('select * from raw_inputs'))==3;p.get_by_role('button',name='取消发送').last.click();p.wait_for_function("!document.getElementById('messages').innerText.includes('第三条取消')");p.screenshot(path=str(out/'queue.png'));p.evaluate('closeSheet(true)');release.set();p.wait_for_function("document.querySelector('#fab').classList.contains('wb-unread')",timeout=10000);p.screenshot(path=str(out/'unread.png'));assert len(calls)==2;load();p.wait_for_function("document.querySelector('#fab').classList.contains('wb-unread')");p.locator('#fab').click();p.get_by_text('收到回复2',exact=False).wait_for();p.wait_for_timeout(1000);p.screenshot(path=str(out/'history.png'));p.evaluate('closeSheet(true)');p.wait_for_function("!document.querySelector('#fab').classList.contains('wb-unread')");assert all(x['status'] in ('succeeded','cancelled') for x in q('select status from ai_jobs'))
   s.model=None;p.locator('#fab').click();fault['offline']=True;send('离线仍保存');p.get_by_text('离线仍保存',exact=True).wait_for();fault['offline']=False;load();p.locator('#fab').click();p.get_by_text('离线仍保存',exact=True).wait_for();p.wait_for_timeout(1500);assert len(q("select * from raw_inputs where text='离线仍保存'"))==1;p.screenshot(path=str(out/'offline.png'))
   # Chromium renders the actual chat UI; fetch/local storage are bridge test doubles.
   pending_count=lambda page: page.evaluate('JSON.parse(window.WeibuPendingChat.list()).length')
   raw_count=lambda: len(q('select text from raw_inputs'))
   submit_count=lambda: sum(1 for path,status in requests if path=='/api/chat-submit')
   pending_before=pending_count(p);raw_before=raw_count();submit_before=submit_count()
   oversized='a '*8000+'x';assert len(oversized)==16001
   p.locator('#input').fill(oversized,timeout=12000);p.locator('#send').click()
   rejected=p.evaluate("(()=>{const e=document.querySelector('#chatError'),i=document.querySelector('#input');return {error:e?.textContent,visible:!!e&&!e.hidden,draftKept:i?.value==='a '.repeat(8000)+'x',pending:JSON.parse(window.WeibuPendingChat.list()).length}})()")
   assert rejected['visible'] and '16001' in rejected['error'] and '16000' in rejected['error']
   assert rejected['draftKept'] and rejected['pending']==pending_before
   assert raw_count()==raw_before and submit_count()==submit_before
   print('PASS Chromium UI / bridge: 16001 codepoints rejected before outbox; draft retained; explicit error')
   assert p.locator('#input').is_visible() and p.locator('#input').input_value()==oversized
   send('短句恢复测试')
   deadline=time.time()+8
   while raw_count()<raw_before+1 and time.time()<deadline:p.wait_for_timeout(100)
   assert raw_count()==raw_before+1 and q("select text from raw_inputs where text='短句恢复测试'")
   p.wait_for_function('JSON.parse(window.WeibuPendingChat.list()).length===0')
   assert submit_count()==submit_before+1 and ('/api/chat-submit',200) in requests and pending_count(p)==0
   print('PASS Chromium UI / bridge: short message accepted after rejection')
   p.close();p2=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);p2.set_default_timeout(6000);p2.on('pageerror',lambda e:errors.append(str(e)));p2.expose_function('testHttp',bridge);p2.set_content(page_html(),wait_until='load');p2.wait_for_function('window.WeibuQueueUI!==undefined');p2.locator('#fab').click();p2.locator('#input').wait_for()
   boundary='a '*7999+'a😀';assert len(boundary)==16000 and len(boundary.encode('utf-16-le'))//2==16001
   p2.locator('#input').fill(boundary,timeout=12000);p2.wait_for_timeout(250);p2.locator('#send').click()
   deadline=time.time()+8
   while raw_count()<raw_before+2 and time.time()<deadline:p2.wait_for_timeout(100)
   rows=q('select text from raw_inputs order by rowid')
   assert len(rows)==raw_before+2 and len(rows[-1]['text'])==16000 and rows[-1]['text']==boundary
   p2.wait_for_function('JSON.parse(window.WeibuPendingChat.list()).length===0')
   assert submit_count()==submit_before+2 and ('/api/chat-submit',200) in requests and pending_count(p2)==0
   print('PASS Chromium UI / bridge: 16000 codepoints accepted at 16001 UTF-16 units')
   assert not errors,errors
   browser.close();print('PASS: FIFO, running cancellation disabled, queued cancellation hidden, unread persists, reply history, local loopback outage, original input saved once')
 finally:release.set();s.shutdown();s.server_close()
