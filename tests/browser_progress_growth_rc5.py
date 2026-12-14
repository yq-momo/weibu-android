import sys,tempfile,shutil,threading,http.client,json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db
from page_assets import render_source
from server import make_server
with tempfile.TemporaryDirectory() as td:
 db=Path(td)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db);init_db(db);b=GatewayBusiness(db)
 import datetime as dt
 from unittest.mock import patch
 from test_rc5_progress_growth import Clock,RealDateTime
 from service import uid
 from gateway import run_chat
 def cmd(k,p):return b.command(k,p,uid(),b.rev())
 def item(title):return cmd('createItem',{'title':title})['itemId']
 def action(i,title):return cmd('decompose',{'itemId':i,'actions':[{'title':title}]})['actionIds'][0]
 with patch('datetime.datetime',Clock):
  Clock.instant=RealDateTime.now(dt.timezone.utc)-dt.timedelta(days=1);yesterday=b.today();i=item('旧事项');a=action(i,'旧行动');cmd('schedule',{'day':yesterday,'actionIds':[a]});j=item('昨日完成事项');a=action(j,'昨日完成');cmd('schedule',{'day':yesterday,'actionIds':[a]});cmd('complete',{'actionId':a})
 i=item('今日事项');today_action=action(i,'今日行动');cmd('schedule',{'day':b.today(),'actionIds':[today_action]});i=item('需继续事项');a=action(i,'第一步');cmd('complete',{'actionId':a});j=item('等反馈事项');a=action(j,'初步尝试');cmd('complete',{'actionId':a})
 def model(msg,tools):return {'content':None,'tool_calls':[{'id':'tc','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':[{'type':'waitForFeedback','payload':{'itemId':j,'question':'哪些题不会？'}}],'reason':'测试','reply':'哪些题不会？'})}}]}
 run_chat(db,{'text':'这个事项下一步？','expectedRevision':b.rev(),'refs':[{'type':'item','id':j}],'context':{}},model);b.c.close()
 server=make_server(db,model=model);threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?session={server.token}'
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);page.set_default_timeout(5000);page.on('pageerror',lambda e: print('PAGE ERROR',e));
   # Chromium sandbox may block direct loopback: forward actual requests to server using test bridge.
   def forward(path,method,body):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode("utf-8") if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();result={'status':r.status,'body':r.read().decode()};c.close();return result
   page.expose_function('testHttp',forward)
   html=render_source(ROOT).decode('utf-8').replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace('new URL(typeof input===\'string\'?input:input.url??String(input),location.href)','new URL(typeof input===\'string\'?input:input.url??String(input),"http://127.0.0.1")').replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
   def load():page.goto('about:blank');page.set_content(html,wait_until='load');page.locator('[data-edit="'+today_action+'"]').wait_for()
   load()
   page.locator('[data-nav=plan]').tap()
   page.locator('[data-view=pool]').first.tap()
   pool=page.locator('#page .pool-list')
   pool.wait_for()
   overdue=pool.locator('.pool').filter(has_text='旧行动')
   assert '原安排 '+yesterday in overdue.inner_text() and overdue.get_by_role('button',name='商量改期：旧行动').is_visible()
   resume=pool.locator('.pool-matter').filter(has_text='需继续事项')
   assert '上一步已完成' in resume.inner_text() and resume.get_by_role('button',name='继续，需继续事项').is_visible()
   wait=pool.locator('.pool-matter').filter(has_text='等反馈事项')
   assert wait.locator('.pool-cue.question').inner_text()=='哪些题不会？'
   assert wait.get_by_role('button',name='回应，等反馈事项').is_visible()
   print('PASS overdue and unresolved/waiting items visible in the existing pool')
   def growth():
    page.locator('[data-nav=growth]').tap()
    page.locator('#page .growth-r25').wait_for()
    result=page.evaluate('growthAwards().map(x=>x.id)')
    assert len(result)==len(set(result))>0
    title=page.locator('.open-piece h3')
    if title.inner_text()!='初次破土':
     page.locator('.collection-item[aria-label^="初次破土，"]').tap()
    assert title.inner_text()=='初次破土'
    return result
   saved=growth()
   print('PASS server-computed actual achievement visible in growth page')
   load()
   assert growth()==saved
   print('PASS award survives actual reload without duplicate award IDs')
   browser.close()
 finally:server.shutdown();server.server_close()
