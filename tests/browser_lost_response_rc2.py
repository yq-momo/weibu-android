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
 i=b.command('createItem',{'title':'测试事项'},'i',b.rev())['itemId'];a=b.command('createAction',{'itemId':i,'title':'测试行动','minutes':25},'a',b.rev())['actionId'];b.command('schedule',{'day':b.today(),'actionIds':[a],'baseline':True},'s',b.rev());b.command('createItem',{'title':'待定事项样例','status':'suspended'},'hold',b.rev());k=b.command('setMethod',{'scope':'化学','key':'学习','content':'先做作业'},'knowledge',b.rev())['knowledgeId'];b.c.close()
 attempts=[]
 def model(msg,tools):
  attempts.append(1)
  return {'content':None,'tool_calls':[{'id':'tc','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':[{'type':'createItem','payload':{'title':'只创建一次'}}],'reason':'测试','reply':'已处理'})}}]}
 server=make_server(db,model=model);threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/?session={server.token}'
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);page.set_default_timeout(5000);page.on('pageerror',lambda e: print('PAGE ERROR',e));
   # Chromium sandbox may block direct loopback: forward actual requests to server using test bridge.
   dropped=[]
   def forward(path,method,body):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode("utf-8") if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();result={'status':r.status,'body':r.read().decode()};c.close();
    if path=='/api/chat' and not dropped:dropped.append(1);return {'status':502,'body':'{\"error\":\"simulated lost response\"}'}
    return result
   page.expose_function('testHttp',forward)
   html=render_source(ROOT).decode('utf-8').replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace('new URL(typeof input===\'string\'?input:input.url??String(input),location.href)','new URL(typeof input===\'string\'?input:input.url??String(input),"http://127.0.0.1")').replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
   def load():page.goto('about:blank');page.set_content(html,wait_until='load');page.locator('[data-edit="'+a+'"]').wait_for()
   load();page.locator('#fab').click();page.locator('#input').fill('模拟写入成功但回复丢失');page.locator('#send').click();page.get_by_text('核对并重试此次提交',exact=True).wait_for();b=GatewayBusiness(db);assert len(b.rows('select * from raw_inputs'))==1;assert len(b.rows("select * from items where title='只创建一次'"))==1;b.c.close();page.get_by_text('核对并重试此次提交',exact=True).click();page.wait_for_function("!Array.from(document.querySelectorAll('button')).some(b=>b.textContent==='核对并重试此次提交')");b=GatewayBusiness(db);assert len(b.rows('select * from raw_inputs'))==1;assert len(b.rows("select * from items where title='只创建一次'"))==1;b.c.close();assert len(attempts)==1;assert '已处理' in page.locator('#messages').inner_text();print('PASS lost HTTP response after successful commit: same request ID retrieves result without duplicate model call or write')
   browser.close()
 finally:server.shutdown();server.server_close()
