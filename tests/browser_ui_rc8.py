"""RC8 UI regression: actual local HTTP business API, mocked external model, mobile Chromium.
Viewport resize simulates keyboard geometry; not native Android IME/insets certification.
"""
import sys,tempfile,shutil,threading,http.client,json,os
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'modules')]
from gateway import GatewayBusiness,init_db,run_chat
from server import make_server
with tempfile.TemporaryDirectory() as td:
 db=Path(td)/'db.sqlite';shutil.copy(ROOT/'weibu-v0.10.sqlite',db);init_db(db);b=GatewayBusiness(db)
 i=b.command('createItem',{'title':'求职作业'},'i',b.rev())['itemId'];a=b.command('createAction',{'itemId':i,'title':'完成结构化学第三章作业','minutes':45,'completionCriterion':'逐题弄懂，标记疑难知识点'},'a',b.rev())['actionId'];b.command('schedule',{'day':b.today(),'actionIds':[a],'baseline':True},'s',b.rev());long_title='写情境化自我介绍（Me-Task-Value，≤500字、3分钟内），定位一句话加专业与主攻岗位的直接连接；1—2个岗位强相关成果按STAR写；能力翻译成岗位价值并有收尾句，不复述简历；字数与时长符合要求。';long_criterion='完成标准：使用真实素材写出清晰的一句话定位，列出一到两条与岗位有关的成果，并检查字数与时长。'+'原始说明不能丢失。'*8
 pending=b.command('createAction',{'itemId':i,'title':long_title,'minutes':45,'completionCriterion':long_criterion},'p',b.rev())['actionId'];short=b.command('createAction',{'itemId':i,'title':'准备求职自我介绍','minutes':30,'completionCriterion':'500字内，用真实成果说明岗位价值','note':'检查表达时长不超过3分钟'},'short',b.rev())['actionId'];b.command('createItem',{'title':'另一个事项','status':'suspended'},'hold',b.rev());day=b.today();b.set_permissions({**b.permissions(),'planning':'confirm'},b.rev());b.c.close()
 def model(msg,tools):return {'content':None,'tool_calls':[{'id':'tc','type':'function','function':{'name':'apply_changes','arguments':json.dumps({'commands':[{'type':'schedule','payload':{'day':day,'actionIds':[short,pending]}}],'reason':'测试排期','reply':'测试提案'})}}]}
 b=GatewayBusiness(db)
 try:
  for n in range(35):
   run_chat(db,{'text':'历史消息 '+str(n),'requestId':'history-'+str(n),'expectedRevision':b.rev()},lambda m,t,n=n:{'content':'答复 '+str(n)+'，'+'长内容。'*12})
 finally:b.c.close()
 server=make_server(db,model=model);threading.Thread(target=server.serve_forever,daemon=True).start()
 screenshots=Path(os.environ.get('WEIBU_SCREENSHOTS',td));screenshots.mkdir(exist_ok=True,parents=True)
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_default_timeout(6500);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   def forward(path,method,body):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15);c.request(method,path,body=body.encode('utf-8') if body else None,headers={'Content-Type':'application/json','X-Weibu-Session':server.token});r=c.getresponse();out={'status':r.status,'body':r.read().decode()};c.close();return out
   page.expose_function('testHttp',forward)
   page.goto(f'http://127.0.0.1:{server.server_port}/?session={server.token}',wait_until='load')
   page.locator('[data-edit="'+a+'"]').wait_for()
   assert page.locator('.task-info').filter(has_text='完成结构化学第三章作业').locator('.plan-card-criterion').inner_text()=='逐题弄懂，标记疑难知识点'
   page.screenshot(path=str(screenshots/'today-390.png'),animations='disabled')
   print('PASS today renders distinct title, completion criterion and duration')
   page.locator('[data-nav="plan"]').click() if page.locator('[data-nav="plan"]').count() else page.get_by_text('规划',exact=True).last.click()
   page.locator('#page [data-view="day"]').click()
   page.locator('.pager-stage').wait_for(state='detached')
   assert page.locator('.ordered .plan-card-title').filter(has_text='完成结构化学第三章作业').count()==1
   page.screenshot(path=str(screenshots/'day-390.png'),animations='disabled')
   page.locator('#page [data-view="matrix"]').click()
   page.locator('.pager-stage').wait_for(state='detached')
   note=page.locator('.matrix-action').filter(has_text='完成结构化学第三章作业')
   assert note.locator('.matrix-title').count()==1
   note.click()
   reader=page.locator('#matrix-reader')
   assert reader.is_visible() and '逐题弄懂，标记疑难知识点' in reader.inner_text()
   assert '完成结构化学第三章作业' in reader.inner_text()
   reader.locator('[data-fold]').click()
   assert reader.is_hidden() and note.get_attribute('aria-expanded')=='false'
   page.screenshot(path=str(screenshots/'matrix-390.png'),animations='disabled')
   print('PASS day and matrix share task semantics; full criterion recoverable')
   page.locator('#page [data-view="pool"]').click()
   page.locator('.pager-stage').wait_for(state='detached');card=page.locator('#page .pool').filter(has_text='Me-Task-');card.wait_for()
   assert card.locator('.plan-card-title').inner_text().endswith('…')
   assert card.locator('.plan-card-extra').get_attribute('open') is None
   assert card.locator('.plan-card-meta').inner_text()=='45 分钟'
   page.screenshot(path=str(screenshots/'pool-390.png'),animations='disabled')
   # Sample before the browser can paint or measure a half-expanded card.
   # Waiting for the later native toggle event would hide a one-frame jump.
   card.evaluate("""el => {
     const details = el.querySelector('.plan-card-extra');
     el.frames = [];
     new MutationObserver(() => queueMicrotask(() => {
       el.frames.push([details.open, el.querySelector('.plan-card-title').innerText,
         el.querySelector('.task-info').classList.contains('revealed')]);
     })).observe(details, {attributes:true, attributeFilter:['open']});
   }""")
   short_title=card.locator('.plan-card-title').inner_text()
   card.locator('summary').click()
   assert long_title in card.inner_text() and long_criterion in card.inner_text()
   assert card.evaluate('el => el.frames') == [[True, long_title, True]]
   card.locator('summary').click()
   assert card.evaluate('el => el.frames') == [[True, long_title, True], [False, short_title, False]]
   assert card.locator('.plan-card-title').inner_text()==short_title
   print('PASS compact pool retains exact full title, completion criterion and duration')
   page.get_by_text('生长',exact=True).last.click();page.locator('#settings').click();assert page.locator('.growth-title h1').count()==0;page.locator('[data-set="connection"]').click();page.locator('#modelStatus').wait_for();assert page.locator('label[for="modelEndpoint"]').inner_text()=='接口地址';assert page.locator('#modelEndpointHelp').is_hidden();assert page.locator('#modelNameHelp').is_hidden();assert page.locator('#modelKeyHelp').is_hidden();page.screenshot(path=str(screenshots/'api-390.png'),animations='disabled');page.locator('[aria-controls="modelEndpointHelp"]').click();assert page.locator('#modelEndpointHelp').is_visible();page.screenshot(path=str(screenshots/'api-help-390.png'),animations='disabled');page.locator('[aria-controls="modelNameHelp"]').click();assert page.locator('#modelEndpointHelp').is_hidden() and page.locator('#modelNameHelp').is_visible();page.locator('[aria-controls="modelNameHelp"]').click();assert page.locator('#modelNameHelp').is_hidden();page.locator('.model-config summary').click();assert 'Bearer' in page.locator('.model-config').inner_text();page.locator('#close').click();print('PASS growth settings remains tappable; API help and exact labels available')
   # Seed only ephemeral UI history, then test dialog entry, no scroll from history, and resize.
   page.locator('#fab').click();page.locator('[data-queue-reply]').last.wait_for();page.wait_for_function("(()=>{const m=document.querySelector('#messages');return m.scrollHeight-m.scrollTop-m.clientHeight<3})()");assert page.evaluate("document.querySelector('#messages').scrollTop>1000");page.screenshot(path=str(screenshots/'chat-390.png'),animations='disabled');print('PASS entering chat lands at latest messages immediately')
   page.locator('#input').fill('这里正在输入一条消息');page.set_viewport_size({'width':390,'height':440});page.locator('#overlay.keyboard').wait_for();box=page.locator('#input').bounding_box();assert box['y']>=0 and box['y']+box['height']<=440;assert page.locator('#send').bounding_box()['y']+page.locator('#send').bounding_box()['height']<=440;page.screenshot(path=str(screenshots/'chat-keyboard-390.png'),animations='disabled');page.locator('#closeChat').click();page.set_viewport_size({'width':390,'height':844});page.locator('#fab').click();assert page.locator('#input').input_value()=='这里正在输入一条消息';print('PASS simulated keyboard resize preserves visible composer/send and draft')
   page.locator('#input').fill('请安排这项求职作业');page.locator('#send').click();page.get_by_text('待你确认 · 尚未写入',exact=True).wait_for();ap=page.locator('.approval-card');assert day in ap.inner_text();assert '45 分钟' in ap.inner_text();assert '写情境化自我介绍' in ap.inner_text();assert ap.locator('details').first.get_attribute('open') is None;assert ap.locator('.approval-action .plan-card-criterion').count()==2;assert ap.locator('.approval-action .plan-card-meta').all_inner_texts()==['30 分钟','45 分钟'];assert '准备求职自我介绍' in ap.inner_text();assert '75 分钟' in ap.inner_text();check=GatewayBusiness(db);assert not any(r.get('action_id') in [pending,short] for r in check.rows('select * from plan_unit_actions'));check.c.close();page.locator('#toast.on').wait_for(state='detached');page.screenshot(path=str(screenshots/'approval-390.png'),animations='disabled');ap.get_by_text('不修改',exact=True).click();page.locator('#approvalList').wait_for(state='hidden');print('PASS real schedule proposal shows date/title/duration and explicit confirmation; rejection works')
   page.locator('#closeChat').click()
   page.set_viewport_size({'width':320,'height':640})
   # Reproduce a keyboard arriving on the first frame of opening the sheet.
   # Keep the animation clock still so a slow test machine cannot mask it.
   freeze = page.add_style_tag(content='.chat-sheet { animation-play-state: paused !important }')
   page.locator('#fab').click()
   page.locator('#input').fill('窄屏输入测试')
   page.set_viewport_size({'width':320,'height':320})
   page.locator('#overlay.keyboard').wait_for()
   for selector in ('#input','#send'):
    box = page.locator(selector).bounding_box()
    assert box['y']>=0 and box['y']+box['height']<=320, (selector,box)
   page.screenshot(path=str(screenshots/'chat-keyboard-320.png'),animations='disabled')
   page.set_viewport_size({'width':320,'height':640})
   page.locator('#overlay.keyboard').wait_for(state='detached')
   assert not page.locator('#sheet').evaluate("el => el.getAnimations().some(a=>a.animationName==='unfold-sheet')")
   assert page.locator('#input').input_value()=='窄屏输入测试'
   freeze.evaluate('el => el.remove()')
   print('PASS narrow 320px keyboard at first frame keeps input/send visible and retains draft on restore')
   assert not errors,errors
   browser.close()
 finally:server.shutdown();server.server_close()
