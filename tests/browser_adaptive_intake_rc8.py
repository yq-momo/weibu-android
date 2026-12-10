"""Three natural-language browser inputs with deterministic mock model + real command API and SQLite.
Tests UI pipeline, NOT model comprehension. No credentials or personal data required.
"""
import datetime as dt,json,os,shutil,sys,tempfile,threading,http.client
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db
from server import make_server

def main():
 with tempfile.TemporaryDirectory() as td:
  db=Path(td)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db);init_db(db);b=GatewayBusiness(db);day=b.today();b.set_permissions({**b.permissions(),'intake':'auto','planning':'auto'},b.rev());b.c.close()
  cases=[('今天想花20分钟读一本喜欢的书。',[{'type':'createItem','payload':{'title':'阅读'},'as':'i'},{'type':'decompose','payload':{'itemId':'i','actions':[{'title':'读喜欢的书','minutes':20}]},'as':'a'},{'type':'schedule','payload':{'day':day,'actionIds':['a:0']}}]),('教育心理学作业今晚23:59截止，上传最终版Word。',[{'type':'createItem','payload':{'title':'教育心理学作业','dueAt':day+'T23:59:00+08:00'},'as':'i'},{'type':'decompose','payload':{'itemId':'i','actions':[{'title':'提交教育心理学作业','completionCriterion':'上传最终版 Word 文档'}]},'as':'a'},{'type':'schedule','payload':{'day':day,'actionIds':['a:0']}}]),('今天下午14:30到16:00有化学教学技能培训。',[{'type':'createCalendar','payload':{'title':'化学教学技能培训','startsAt':day+'T14:30:00+08:00','endsAt':day+'T16:00:00+08:00','timezone':'Asia/Shanghai'}}])]
  calls=[]
  def model(msg,tools):
   index=len(calls);assert index<len(cases),'unexpected model call';utterance,commands=cases[index];assert utterance in json.dumps(msg,ensure_ascii=False);calls.append(utterance);return {'content':None,'tool_calls':[{'id':'tc','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':commands,'reason':'固定测试提案','reply':'固定测试回复'},ensure_ascii=False)}}]}
  server=make_server(db,model=model);threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_default_timeout(8500);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    def forward(path,method,body):
     c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode() if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();v={'status':r.status,'body':r.read().decode()};c.close();return v
    page.expose_function('testHttp',forward)
    html=(ROOT/'frontend/index.html').read_text().replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace('new URL(typeof input===\'string\'?input:input.url??String(input),location.href)','new URL(typeof input===\'string\'?input:input.url??String(input),"http://127.0.0.1")').replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
    page.goto('about:blank');page.set_content(html,wait_until='load');page.locator('.todo-list').wait_for();page.locator('#fab').click()
    for index,(utterance,_) in enumerate(cases):
     page.locator('#input').fill(utterance);page.locator('#send').click()
     if index==2:
      page.get_by_text('待你确认 · 尚未写入',exact=True).wait_for();b=GatewayBusiness(db);assert not b.rows('SELECT id FROM calendar_events');b.c.close();page.get_by_text('确认全部',exact=True).click();page.wait_for_function("document.querySelector('#approvalList').hidden")
     else:
      page.wait_for_function('(n)=>document.querySelectorAll("#messages .msg.assistant").length>=n',arg=index+1);page.wait_for_function("!document.querySelector('#send').classList.contains('is-processing')")
     page.wait_for_function('()=>!document.querySelector("#send").classList.contains("is-processing")')
    page.locator('#closeChat').click();page.evaluate('refreshBusiness()');page.locator('.task-info').filter(has_text='读喜欢的书').wait_for();page.locator('.task-info').filter(has_text='提交教育心理学作业').wait_for();assert '事项截止 今天 23:59' in page.locator('.task-info').filter(has_text='提交教育心理学作业').inner_text();assert page.locator('.today-events').filter(has_text='化学教学技能培训').count()==1
    b=GatewayBusiness(db);assert len(b.rows('SELECT * FROM actions'))==2;assert len(b.rows('SELECT * FROM calendar_events'))==1;b.c.close();assert len(calls)==3 and not errors,errors;print('PASS 3 scripted natural-language inputs -> actual chat transport, commands, SQLite, UI; calendar explicitly confirmed');browser.close()
  finally:server.shutdown();server.server_close()
if __name__=='__main__':main()
