"""Actual local database/API and Chromium, plus separately labeled future-contract projection fixtures.
No remote model is configured. Fixture-only fields are never persisted or claimed supported by RC7.
"""
import datetime as dt, json, os, shutil, sys, tempfile, threading, http.client
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db
from page_assets import render_source
from server import make_server

def main():
 with tempfile.TemporaryDirectory() as td:
  db=Path(td)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db);init_db(db);b=GatewayBusiness(db)
  day=b.today(); date=dt.date.fromisoformat(day); tomorrow=str(date+dt.timedelta(days=1)); near=str(date+dt.timedelta(days=2)); far=str(date+dt.timedelta(days=31)); op=0
  def cmd(k,p):
   nonlocal op;op+=1;return b.command(k,p,f'adaptive-{op}',b.rev())
  def item(title,due=None):return cmd('createItem',{'title':title,**({'dueAt':due} if due else {})})['itemId']
  def action(i,title,**kw):return cmd('createAction',{'itemId':i,'title':title,**kw})['actionId']
  goal=item('结构化学期末复习',far);ordinary=action(goal,'完成第三章作业',minutes=45,completionCriterion='逐题弄懂，标记疑难知识点',note='遇到不会的题先查教材，记录疑问。');stage=action(goal,'完成第三章专项练习',minutes=30,completionCriterion='订正错题');independent=item('教育心理学作业',day+'T23:59:00+08:00');submit=action(independent,'提交教育心理学作业',completionCriterion='上传最终版 Word 文档');errand=item('领取材料');collect=action(errand,'领取考试材料',note='携带身份证、学生证');leisure=item('日常阅读');read=action(leisure,'读喜欢的书',minutes=20);legacy=action(goal,'整理结构化学第三章的全部错题及知识点，逐个标注原因并总结错题对应的解法和知识体系',completionCriterion='完成一份错题记录，保留所有错题的原因以及解题过程。'+'原始标准不丢失。'*8,minutes=40)
  cmd('schedule',{'day':day,'actionIds':[ordinary,stage,submit,collect,read,legacy],'baseline':True});ev=cmd('createCalendar',{'title':'化学教学技能培训','startsAt':day+'T14:30:00+08:00','endsAt':day+'T16:00:00+08:00','timezone':'Asia/Shanghai'})['calendarId'];actual=b.projection();b.c.close()
  server=make_server(db);threading.Thread(target=server.serve_forever,daemon=True).start();out=Path(os.environ.get('WEIBU_SCREENSHOTS',td));out.mkdir(parents=True,exist_ok=True)
  try:
   with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_default_timeout(6500);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    def forward(path,method,body):
     c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode() if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();v={'status':r.status,'body':r.read().decode()};c.close();return v
    page.expose_function('testHttp',forward)
    html=render_source(ROOT).decode('utf-8').replace('__WEIBU_SESSION__',server.token).replace('<head>','<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>',1).replace('new URL(typeof input===\'string\'?input:input.url??String(input),location.href)','new URL(typeof input===\'string\'?input:input.url??String(input),"http://127.0.0.1")').replace("new URL(endpoint,location.href)","new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
    page.goto('about:blank');page.set_content(html,wait_until='load');page.locator('[data-edit="'+ordinary+'"]').wait_for()
    def card(id):return page.locator('.task').filter(has=page.locator('[data-edit="'+id+'"]'))
    assert card(ordinary).locator('.task-important').count()==0;assert card(ordinary).locator('.plan-card-meta').inner_text()=='45 分钟';card(ordinary).locator('summary').click();assert far in card(ordinary).inner_text();assert '事项截止' in card(ordinary).inner_text() and '行动截止' not in card(ordinary).inner_text();card(ordinary).locator('summary').click();print('PASS real DB: remote parent deadline hidden in list, preserved in detail')
    assert '事项截止 今天 23:59' in card(submit).locator('.task-important').inner_text();assert '行动截止' not in card(submit).inner_text();assert card(submit).locator('.plan-card-meta').count()==0;print('PASS real DB: hard item deadline labeled at correct scope; missing duration not invented')
    assert page.locator('.today-events, .event-info').count() == 0
    assert page.locator('.task [data-check]').count() == 6
    page.locator('[data-nav="plan"]').click()
    assert page.locator('.calendar-times .event-info').filter(has_text='化学教学技能培训').locator('time').inner_text() == '14:30–16:00'
    assert page.locator('.calendar-times [data-check]').count() == 0
    page.locator('[data-nav="today"]').click()
    page.locator('[data-nav="today"][aria-current="page"]').wait_for()
    card(ordinary).wait_for(state='visible')
    print('PASS real DB: fixed calendar event separate from six action checkmarks')
    assert card(read).locator('.task-important').count()==0;assert card(read).locator('.plan-card-criterion').count()==0;assert card(legacy).locator('.plan-card-title').inner_text().endswith('…');card(legacy).locator('summary').click();assert '原始标准不丢失。'*8 in card(legacy).inner_text();card(legacy).locator('summary').click();print('PASS real DB: optional fields and legacy long text')
    page.evaluate('document.querySelector("main").scrollTop=0');page.screenshot(path=str(out/'real-today-390.png'),animations='disabled')
    card(ordinary).locator('summary').click();card(ordinary).locator('[data-detail-edit]').click();page.locator('#editTitle').wait_for();page.locator('#editTitle').fill('完成第三章作业并订正');page.locator('#saveEdit').click();page.wait_for_function("document.querySelector('[data-edit=\"'+id+'\"]')?.textContent.includes('并订正')".replace("'+id+'",ordinary));check=GatewayBusiness(db);assert check.one('actions',ordinary)['title']=='完成第三章作业并订正';check.c.close();print('PASS real DB: expanded detail edit writes through existing business command')
    # Independent preview only. Use the actual projection as base; add proposed contract fields; no DB writes.
    fixture=json.loads(json.dumps(actual));fixture['stages']=[{'id':'test-stage','itemId':goal,'title':'第三章复习','dueAt':tomorrow},{'id':'far-stage','itemId':goal,'title':'远期阶段','targetDate':far}]
    for a in fixture['actions']:
     if a['id']==stage:a.update(stageId='test-stage')
     if a['id']==ordinary:a.update(stageId='far-stage')
     if a['id']==submit:a.update(actionDueAt=day+'T22:30:00+08:00',priority='urgent')
     if a['id']==collect:a.update(location='学院教务办公室',essentialConditions=['携带身份证','携带学生证','第三项必要条件仅在详情展示'])
    for e in fixture['schedules']:
     if e['id']==ev:e.update(location='化学化工学院 302 室')
    page.evaluate('(data)=>{applyBusiness(data);render()}',fixture);page.locator('[data-edit="'+stage+'"]').wait_for()
    assert '第三章复习 · 阶段截止 明天' in card(stage).locator('.task-important').inner_text();assert '行动截止' not in card(stage).inner_text();assert card(ordinary).locator('.task-important').count()==0
    assert '行动截止 今天 22:30' in card(submit).locator('.task-important').inner_text() and '事项截止 今天 23:59' in card(submit).locator('.task-important').inner_text();assert '紧急' in card(submit).locator('.plan-card-meta').inner_text();print('PASS fixture: distinct action/phase/item dates, near/far display, priority')
    assert '地点 · 学院教务办公室' in card(collect).locator('.task-important').inner_text();assert '携带身份证' in card(collect).locator('.task-important').inner_text();assert '第三项必要条件' not in card(collect).locator('.task-important').inner_text();assert '另有 1 项必要条件' in card(collect).locator('.task-important').inner_text()
    page.locator('[data-nav="plan"]').click()
    assert '化学化工学院 302 室' in page.locator('.calendar-times').inner_text()
    page.locator('[data-nav="today"]').click()
    page.locator('[data-nav="today"][aria-current="page"]').wait_for()
    card(ordinary).wait_for(state='visible')
    print('PASS fixture: location and essential conditions are visible when relevant; fixed event location')
    page.wait_for_function("!document.querySelector('#toast').classList.contains('on')");page.evaluate('document.querySelector("main").scrollTop=0');page.screenshot(path=str(out/'contract-top-390.png'),animations='disabled');page.evaluate('document.querySelector("main").scrollTop=155');page.screenshot(path=str(out/'contract-today-390.png'),animations='disabled');card(collect).locator('summary').click();assert '第三项必要条件仅在详情展示' in card(collect).inner_text();card(collect).scroll_into_view_if_needed();page.wait_for_function("Math.abs(Number(document.querySelector('.vine-svg').getAttribute('viewBox').split(' ')[3])-document.querySelector('.todo-list').getBoundingClientRect().height)<2");page.screenshot(path=str(out/'contract-expanded-390.png'),animations='disabled');card(collect).locator('summary').click();page.set_viewport_size({'width':320,'height':640});page.evaluate('document.querySelector("main").scrollTop=0');assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(out/'contract-320.png'),animations='disabled');print('PASS fixture: full context recoverable, 320px no horizontal page overflow');assert not errors,errors
    check=GatewayBusiness(db);assert check.one('actions',submit).get('actionDueAt') is None;assert check.one('actions',collect).get('location') is None;check.c.close();print('PASS fixture isolation: unsupported fields never written to real database');browser.close()
  finally:server.shutdown();server.server_close()
if __name__=='__main__':main()
