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
 conf=Path(td)/"model-config.json";conf.write_text("broken");server=make_server(db,config_path=conf,version_name='0.1-rc7',version_code=7,release_channel='');threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?session={server.token}'
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);page.set_default_timeout(5000);page.on('pageerror',lambda e: print('PAGE ERROR',e));
   # Chromium sandbox may block direct loopback: forward actual requests to server using test bridge.
   def forward(path,method,body):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode("utf-8") if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();result={'status':r.status,'body':r.read().decode()};c.close();return result
   page.expose_function('testHttp',forward)
   html=render_source(ROOT).decode('utf-8').replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace('new URL(typeof input===\'string\'?input:input.url??String(input),location.href)','new URL(typeof input===\'string\'?input:input.url??String(input),"http://127.0.0.1")').replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
   def load():page.goto('about:blank');page.set_content(html,wait_until='load');page.locator('[data-edit="'+a+'"]').wait_for()
   load();page.get_by_text('生长',exact=True).last.click();page.locator('#settings').click();page.locator('[data-set="feedback"]').click();page.get_by_text('已保存 0 条建议。',exact=True).wait_for();assert page.locator('#exportFeedback').is_disabled();page.locator('#feedbackText').fill('建议：优化跨日任务\n<script>原话</script>');page.locator('#saveFeedback').click();page.get_by_text('已保存 1 条建议。',exact=True).wait_for();assert page.locator('#feedbackRecords').inner_text().find('<script>原话</script>')>=0;print('PASS settings feedback saved; no HTML execution')
   with page.expect_download() as event:page.locator('#exportFeedback').click()
   download=event.value;data=Path(download.path()).read_text();assert '优化跨日任务' in data and '0.1-rc7（7）' in data and '测试行动' not in data;print('PASS real Chromium Markdown download excludes unrelated tasks')
   load();page.locator('#fab').click();page.locator('[data-quick="3"]').click();page.get_by_text('已保存 1 条建议。',exact=True).wait_for();page.locator('#feedbackText').fill('第二条');page.locator('#saveFeedback').click();page.get_by_text('已保存 2 条建议。',exact=True).wait_for();print('PASS feedback quick entry survives reload and writes independently')
   load();page.get_by_text('生长',exact=True).last.click();page.locator('#settings').click();page.locator('[data-set="version"]').click();page.get_by_text('当前版本 0.1-rc7（7）',exact=True).wait_for();assert page.locator('#checkUpdate').is_disabled();assert '尚未配置' in page.locator('#updateStatus').inner_text();print('PASS no configured release channel is not falsely reported current')
   server.release_channel='https://example.test/manifest.json';load();page.get_by_text('生长',exact=True).last.click();page.locator('#settings').click();page.locator('[data-set="version"]').click();page.get_by_text('点击检查更新。',exact=True).wait_for()
   with patch('server.check_update',return_value={'status':'available','message':'发现新版本','versionName':'0.1-rc8','notes':'测试更新说明','downloadUrl':'https://example.test/release'}):
    page.locator('#checkUpdate').click();page.get_by_text('新版本 0.1-rc8',exact=True).wait_for();assert page.get_by_text('前往发布渠道下载',exact=True).get_attribute('href')=='https://example.test/release';assert page.get_by_text('测试更新说明',exact=True).count()==1
   print('PASS configured update check renders actual candidate link and notes (mock release)')
   browser.close()
 finally:server.shutdown();server.server_close()
