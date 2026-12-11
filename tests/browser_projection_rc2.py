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
 i=b.command('createItem',{'title':'测试事项'},'i',b.rev())['itemId'];a=b.command('createAction',{'itemId':i,'title':'提交化学作业','completionCriterion':'全部十题订正并上传'},'a',b.rev())['actionId'];b.command('schedule',{'day':b.today(),'actionIds':[a],'baseline':True},'s',b.rev());far=b.command('createAction',{'itemId':i,'title':'远期已安排'},'far',b.rev())['actionId'];import datetime as dt;far_day=(dt.date.fromisoformat(b.today())+dt.timedelta(days=14)).isoformat();b.command('schedule',{'day':far_day,'actionIds':[far]},'far-s',b.rev());ready=b.command('createAction',{'itemId':i,'title':'真实未安排'},'ready',b.rev())['actionId'];b.command('createItem',{'title':'待定事项样例','status':'suspended'},'hold',b.rev());projection=b.projection();assert any(p['date']==far_day for p in projection['plans']);assert far not in projection['readyActionIds'];assert ready in projection['readyActionIds'];assert all(p['date']!=far_day for p in b.context_for('plan')['plans']);b.c.close()
 def model(msg,tools):return {'content':None,'tool_calls':[{'id':'tc','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':[{'type':'createItem','payload':{'title':'AI接口测试事项','status':'suspended'}}],'reason':'测试模型结构化提案','reply':'测试提案已提交'})}}]}
 server=make_server(db,model=model);threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?session={server.token}'
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,reduced_motion='reduce');page.set_default_timeout(5000);page.on('pageerror',lambda e: print('PAGE ERROR',e));
   # Chromium sandbox may block direct loopback: forward actual requests to server using test bridge.
   def forward(path,method,body):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode("utf-8") if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();result={'status':r.status,'body':r.read().decode()};c.close();return result
   page.expose_function('testHttp',forward)
   html=render_source(ROOT).decode('utf-8').replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace('new URL(typeof input===\'string\'?input:input.url??String(input),location.href)','new URL(typeof input===\'string\'?input:input.url??String(input),"http://127.0.0.1")').replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
   def load():page.goto('about:blank');page.set_content(html,wait_until='load');page.locator('[data-edit="'+a+'"]').wait_for()
   load()
   card=page.locator('.task').filter(has=page.locator('[data-edit="'+a+'"]'))
   assert card.locator('.plan-card-title').inner_text()=='提交化学作业'
   assert card.locator('.plan-card-criterion').inner_text()=='全部十题订正并上传'
   assert '时长待定' not in card.inner_text()
   assert '0 分钟' not in card.inner_text()
   assert card.locator('.fact-time').count()==0
   page.locator('[data-edit="'+a+'"]').dblclick()
   assert page.locator('#editMin').input_value()==''
   assert page.locator('#editCriterion').input_value()=='全部十题订正并上传'
   page.locator('#editNote').fill('仅修改备注')
   page.locator('#saveEdit').click()
   page.wait_for_function("!document.querySelector('#overlay').classList.contains('open')")
   b=GatewayBusiness(db);row=b.one('actions',a)
   assert row['note']=='仅修改备注' and row['estimated_minutes'] is None and row['completion_criterion']=='全部十题订正并上传'
   b.c.close()
   assert card.locator('.plan-card-title').inner_text()=='提交化学作业'
   assert card.locator('.plan-card-criterion').inner_text()=='全部十题订正并上传'
   assert card.locator('.fact-time').count()==0
   print('PASS title and criterion share a card; unknown estimate remains unset and undisplayed while editing note')

   page.locator('[data-edit="'+a+'"]').dblclick()
   page.locator('#editCriterion').fill('全部十题订正')
   page.locator('#editMin').fill('45')
   page.locator('#saveEdit').click()
   page.wait_for_function("!document.querySelector('#overlay').classList.contains('open')")
   b=GatewayBusiness(db);row=b.one('actions',a)
   assert row['title']=='提交化学作业' and row['completion_criterion']=='全部十题订正' and row['estimated_minutes']==45
   b.c.close()
   assert card.locator('.plan-card-title').inner_text()=='提交化学作业'
   assert card.locator('.plan-card-criterion').inner_text()=='全部十题订正'
   assert '45 分钟' in card.inner_text()
   assert card.locator('.fact-time').inner_text()=='45 分钟'

   page.locator('[data-edit="'+a+'"]').dblclick()
   page.locator('#editMin').fill('')
   page.locator('#saveEdit').click()
   page.wait_for_function("!document.querySelector('#overlay').classList.contains('open')")
   b=GatewayBusiness(db);row=b.one('actions',a)
   assert row['estimated_minutes'] is None
   b.c.close()
   assert card.locator('.plan-card-title').inner_text()=='提交化学作业'
   assert card.locator('.plan-card-criterion').inner_text()=='全部十题订正'
   assert '45 分钟' not in card.inner_text()
   assert card.locator('.fact-time').count()==0
   print('PASS criterion edit and estimate set/clear persist and project separately')
   page.get_by_text('规划',exact=True).last.click();page.locator('[data-view="pool"]').first.click();page.locator('.pool-list').wait_for();assert '真实未安排' in page.locator('.pool-list').inner_text();assert '远期已安排' not in page.locator('.pool-list').inner_text();page.locator('[data-view="day"]').first.click();page.locator('.plan-calendar').wait_for();page.locator('[data-week="1"]').first.click();page.locator('[data-day="7"]').wait_for();page.locator('[data-week="1"]').first.click();page.locator('[data-day="14"]').first.click();assert '远期已安排' in page.locator('.action-block').inner_text();print('PASS actual ready pool authoritative; 14-day plan visible; AI context remains seven-day scope')
   browser.close()
 finally:server.shutdown();server.server_close()
