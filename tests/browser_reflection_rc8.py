"""Real local SQLite + Chromium UI; deterministic model stub, not a live API test."""
import os,sys,tempfile,shutil,threading,time,json,http.client
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from server import make_server
from gateway import GatewayBusiness
from reflection import ago

REPLY='这次协作反思发现：目前记录还不足以判断长期偏好。建议下一周在拆解前先核对已有学习方法，减少没有证据的推断。你认可这种调整吗？（测试模型示例）'

def model(msgs,tools):
 from reflection_skill import SOURCES
 assert '本次是协作反思，只读' in msgs[0]['content']
 assert {t['function']['name'] for t in tools}=={'read_reflection_evidence','finish_reflection'}
 if not any(m['role']=='tool' for m in msgs):
  return {'tool_calls':[{'id':k,'type':'function','function':{'name':'read_reflection_evidence','arguments':json.dumps({'kind':k})}} for k in SOURCES]}
 assert len([m for m in msgs if m['role']=='tool'])==len(SOURCES)
 return {'tool_calls':[{'id':'finish','type':'function','function':{'name':'finish_reflection','arguments':json.dumps({'reply':REPLY})}}]}

def wait_for(server,ident,status='succeeded'):
 for _ in range(200):
  r=next((x for x in server.reflections.status()['records'] if x['id']==ident),None)
  if r and r['status']==status:return r
  time.sleep(.05)
 raise AssertionError(server.reflections.status())

with tempfile.TemporaryDirectory() as td:
 db=Path(td)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db)
 server=make_server(db,model=model);threading.Thread(target=server.serve_forever,daemon=True).start()
 shots=Path(os.getenv('WEIBU_SCREENSHOTS',td));shots.mkdir(parents=True,exist_ok=True)
 try:
  assert server.reflections.request() is None
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,device_scale_factor=1,reduced_motion='reduce');page.set_default_timeout(10000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   def forward(path,method,body):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode('utf-8') if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();out={'status':r.status,'body':r.read().decode()};c.close();return out
   page.expose_function('testHttp',forward)
   html=(ROOT/'frontend/index.html').read_text().replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace("new URL(typeof input==='string'?input:input.url??String(input),location.href)","new URL(typeof input==='string'?input:input.url??String(input),'http://127.0.0.1')").replace('new URL(endpoint,location.href)',"new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
   page.goto('about:blank');page.set_content(html,wait_until='load')
   page.wait_for_function('!!businessSnapshot')
   page.get_by_role('button',name='生长',exact=True).click()
   btn=page.locator('#collaborationReflection');assert not btn.is_visible();page.screenshot(path=str(shots/'01-growth.png'),animations='disabled');page.locator('.growth-understand summary').click();btn.wait_for();assert page.locator('#growthDefine').inner_text().strip().startswith('补充与纠正');assert btn.inner_text().strip().startswith('微步自省');
   for width in (320,390):
    page.set_viewport_size({'width':width,'height':844});a=page.locator('#growthDefine').bounding_box();z=btn.bounding_box();assert abs(a['y']-z['y'])<1 and a['x']+a['width']<z['x'] and z['x']+z['width']<=width and min(a['height'],z['height'])>=44,(a,z)
   print('PASS both actions on one row at 320/390px');page.screenshot(path=str(shots/'02-expanded.png'),animations='disabled');assert page.locator('.growth-understand').get_attribute('open') is not None
   btn.click();page.get_by_text(REPLY,exact=False).wait_for();page.screenshot(path=str(shots/'03-reflection-chat.png'),animations='disabled')
   records=server.reflections.status()['records'];assert len(records)==1 and records[0]['trigger']=='manual' and records[0]['status']=='succeeded';assert server.reflections.request() is None
   b=GatewayBusiness(db);assert b.c.execute('SELECT COUNT(*) FROM personal_knowledge').fetchone()[0]==0;b.c.close();print('PASS manual button auto-submits, result appears in chat, no knowledge write')
   page.locator('#closeChat').click();page.locator('#fab').click();page.get_by_text(REPLY,exact=False).wait_for();assert not errors,errors;browser.close();print('PASS report reloads in existing chat')
  b=GatewayBusiness(db);b.c.execute("UPDATE ai_jobs SET updated_at=? WHERE id=?",(ago(days=8),records[0]['id']));b.c.close()
  ident=server.reflections.request();assert ident;wait_for(server,ident);assert server.reflections.request() is None;assert server.reflections.status()['records'][0]['trigger']=='auto';print('PASS overdue background trigger once; next cycle reset by successful report')
  # Attempt to write during reflection, must fail without modifying knowledge.
  def unsafe(msg,tools):return {'tool_calls':[{'id':'x','function':{'name':'apply_changes','arguments':json.dumps({'commands':[{'type':'setKnowledge','payload':{'content':'测试不应写入','kind':'rule'}}],'reason':'test','reply':'test'})}}]}
  server.model=unsafe;ident=server.reflections.request(manual=True);wait_for(server,ident,'retry');assert server.reflections.status()['lastSuccess'] is not None;b=GatewayBusiness(db);assert b.c.execute('SELECT COUNT(*) FROM personal_knowledge').fetchone()[0]==0;b.c.close();print('PASS reflection rejects writes; failed attempt does not replace successful timestamp')
 finally:
  server.reflections.stop.set();server.shutdown();server.server_close()
