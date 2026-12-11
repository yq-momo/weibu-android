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
   load();page.get_by_text('生长',exact=True).last.click();page.locator('#settings').click();page.locator('[data-set="connection"]').click();page.get_by_text('原配置无法读取，请重新配置；本地任务仍可使用。',exact=True).wait_for();print('PASS corrupt config: actual local tasks and settings accessible')
   page.locator('#modelEndpoint').fill('https://example.invalid/v1/chat/completions');page.locator('#modelName').fill('mock');page.locator('#modelKey').fill('mock-key');
   with patch.object(Model,'probe',return_value={'ok':False,'code':'tools_unverified','message':'模型有响应，但未完成工具调用测试。'}) as probe:
    page.locator('#testModel').click();page.get_by_text('模型有响应，但未完成工具调用测试。',exact=True).wait_for();assert probe.call_count==1;assert conf.read_text()=='broken';assert server.model is None;print('PASS failed probe shows reason and does not save config')
   with patch.object(Model,'probe',return_value={'ok':True,'code':'tool_roundtrip','message':'连接成功，基本工具调用格式验证通过。'}) as probe:
    page.locator('#testModel').click();page.get_by_text('连接成功，基本工具调用格式验证通过。',exact=True).wait_for();assert probe.call_count==1;assert server.model is None;print('PASS successful probe does not save configuration')
   page.locator('#modelName').fill('mock-2');page.get_by_text('配置已修改（尚未测试）',exact=True).wait_for();page.locator('#saveSetting').click();page.get_by_text('已保存模型配置',exact=True).wait_for();assert json.loads(conf.read_text())['model']=='mock-2';assert server.config_error is False;print('PASS editing invalidates test result; explicit save repairs config')
   browser.close()
 finally:server.shutdown();server.server_close()
