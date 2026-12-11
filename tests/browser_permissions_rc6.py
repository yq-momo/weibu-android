import sys,tempfile,shutil,threading,http.client,json
import os
from unittest.mock import patch
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db,Model
from page_assets import render_source
from server import make_server
with tempfile.TemporaryDirectory() as td:
 db=Path(td)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db);init_db(db);b=GatewayBusiness(db)
 i=b.command('createItem',{'title':'测试事项'},'i',b.rev())['itemId'];a=b.command('createAction',{'itemId':i,'title':'测试行动','minutes':25},'a',b.rev())['actionId'];b.command('schedule',{'day':b.today(),'actionIds':[a],'baseline':True},'s',b.rev());b.command('createItem',{'title':'待定事项样例','status':'suspended'},'hold',b.rev());b.c.close()
 def model(msg,tools):return {'content':None,'tool_calls':[{'id':'tc','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':[{'type':'createItem','payload':{'title':'AI接口测试事项','status':'suspended'}}],'reason':'测试模型结构化提案','reply':'测试提案已提交'})}}]}
 conf=Path(td)/"model-config.json";conf.write_text("broken");server=make_server(db,config_path=conf);threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?session={server.token}'
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);page.set_default_timeout(5000);page.on('pageerror',lambda e: print('PAGE ERROR',e));
   # Chromium sandbox may block direct loopback: forward actual requests to server using test bridge.
   def forward(path,method,body):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode("utf-8") if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();result={'status':r.status,'body':r.read().decode()};c.close();return result
   page.expose_function('testHttp',forward)
   html=render_source(ROOT).decode('utf-8').replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace('new URL(typeof input===\'string\'?input:input.url??String(input),location.href)','new URL(typeof input===\'string\'?input:input.url??String(input),"http://127.0.0.1")').replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
   def load():page.goto('about:blank');page.set_content(html,wait_until='load');page.locator('[data-edit="'+a+'"]').wait_for()
   load();page.get_by_text('生长',exact=True).last.click();page.locator('#settings').click();assert page.locator('[data-set="fab"]').count()==0;assert page.locator('#fab').count()==1;page.locator('[data-set="permissions"]').click();page.get_by_text('权限已读取。',exact=True).wait_for();assert page.locator('[data-permission="planning"][data-mode="auto"]').get_attribute('aria-pressed')=='true';assert page.locator('[data-permission="calendar"][data-mode="auto"]').count()==0;print('PASS settings removes FAB option, retains entry, default policy and safety floor displayed')
   page.locator('[data-permission="planning"][data-mode="deny"]').click();page.locator('#savePermissions').click();page.get_by_text('已保存。旧提案如已过期，请重新发起。',exact=True).wait_for();check=GatewayBusiness(db);assert check.permissions()['planning']=='deny';check.c.close();print('PASS actual UI saves policy to SQLite')
   load();page.get_by_text('生长',exact=True).last.click();page.locator('#settings').click();page.locator('[data-set="permissions"]').click();page.get_by_text('权限已读取。',exact=True).wait_for();assert page.locator('[data-permission="planning"][data-mode="deny"]').get_attribute('aria-pressed')=='true';page.locator('#resetPermissions').click();assert page.locator('[data-permission="planning"][data-mode="auto"]').get_attribute('aria-pressed')=='true';check=GatewayBusiness(db);assert check.permissions()['planning']=='deny';check.c.close();page.locator('#savePermissions').click();page.get_by_text('已保存。旧提案如已过期，请重新发起。',exact=True).wait_for();check=GatewayBusiness(db);assert check.permissions()['planning']=='auto';check.c.close();print('PASS page reload preserves settings; restore default only persists on save')
   browser.close()
 finally:server.shutdown();server.server_close()
