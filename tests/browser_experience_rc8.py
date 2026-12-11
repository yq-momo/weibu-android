"""Mobile Chromium experience regression against an isolated real local backend, no model.
Run from repo: python tests/browser_experience_rc8.py (requires Playwright/Chromium).
"""
import http.client, json, os, shutil, sys, tempfile, threading
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'modules')]
from gateway import GatewayBusiness, init_db
from page_assets import render_source
from server import make_server

with tempfile.TemporaryDirectory() as td:
    db = Path(td) / 'db.sqlite'
    shutil.copy(ROOT / 'weibu-v0.10.sqlite', db)
    init_db(db)
    b = GatewayBusiness(db)
    def cmd(kind, payload):
        return b.command(kind, payload, f'qa-{b.rev()}', b.rev())
    item = cmd('createItem', {'title': '结构化学作业'})['itemId']
    future = cmd('createAction', {'itemId': item, 'title': '整理第三章错题', 'minutes': 25})['actionId']
    shop = cmd('createItem', {'title': '生活采购'})['itemId']
    pending = cmd('createAction', {'itemId': shop, 'title': '买洗衣液', 'minutes': 15})['actionId']
    tomorrow = (date.fromisoformat(b.today()) + timedelta(days=1)).isoformat()
    cmd('schedule', {'day': tomorrow, 'actionIds': [future]})
    b.c.close()
    server = make_server(db)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, reduced_motion='reduce')
            page.set_default_timeout(6500)
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            def forward(path, method, body):
                c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=15)
                c.request(method, path, body=body.encode('utf-8') if body else None, headers={'Content-Type': 'application/json', 'X-Weibu-Session': server.token})
                r = c.getresponse()
                out = {'status': r.status, 'body': r.read().decode()}
                c.close()
                return out
            # Browser transport bridge only; all API reads/writes reach the real server.
            page.expose_function('testHttp', forward)
            html = render_source(ROOT).decode('utf-8').replace('__WEIBU_SESSION__', server.token).replace('<head>', '<head><script>window.fetch=async(input,opts={})=>{const path=typeof input==="string"?input:input.pathname;const r=await window.testHttp(path,opts.method||"GET",opts.body||null);return new Response(r.body,{status:r.status,headers:{"Content-Type":"application/json"}})};</script>', 1).replace("new URL(typeof input==='string'?input:input.url??String(input),location.href)", "new URL(typeof input==='string'?input:input.url??String(input),'http://127.0.0.1')").replace('new URL(endpoint,location.href)', "new URL(endpoint,'http://127.0.0.1')").replace('fetch(url,{method:', 'fetch(url.pathname,{method:')
            page.goto('about:blank')
            page.set_content(html, wait_until='load')
            page.locator('[data-nav="plan"]').click()
            page.locator('[data-day="1"]').click()
            row = page.locator(f'.ordered [data-edit="{future}"]')
            row.click()
            assert not page.locator('#editTitle').is_visible()
            row.click()
            page.locator('#editTitle').fill('复查第三章三道错题')
            page.locator('#saveEdit').click()
            page.locator('#page').get_by_text('复查第三章三道错题', exact=True).wait_for()
            print('PASS future edit')
            page.locator('[data-view="matrix"]').click()
            row = page.locator(f'.matrix-action[data-edit="{future}"]')
            row.focus()
            row.press('Enter')
            assert page.locator('#editTitle').is_visible()
            page.locator('#cancel').click()
            print('PASS matrix keyboard edit/cancel')
            page.locator('[data-view="pool"]').click()
            page.locator(f'.pool-content[data-edit="{pending}"]').dblclick()
            page.locator('#editTitle').fill('买无香型洗衣液')
            page.locator('#saveEdit').click()
            page.locator('#page').get_by_text('买无香型洗衣液', exact=True).wait_for()
            print('PASS pool edit')
            button = page.get_by_role('button', name='安排日期：买无香型洗衣液')
            button.click()
            page.locator('#close').click()
            assert button.is_visible()
            print('PASS cancel preserves pool')
            button.click()
            page.locator('#manualPlanDate').fill(tomorrow)
            page.locator('#manualPlanSave').click()
            button.wait_for(state='detached')
            page.locator('[data-view="day"]').click()
            page.locator('[data-day="1"]').click()
            page.locator('#page').get_by_text('买无香型洗衣液', exact=True).wait_for()
            state = page.evaluate("async()=>await (await fetch('/api/state')).json()")
            units = next(p['units'] for p in state['plans'] if p['date'] == tomorrow)
            assert sum(pending in u['actionIds'] for u in units) == 1
            assert any(u['actionIds'] == [pending] for u in units)
            assert not errors, errors
            print('PASS direct scheduling persisted once in real backend')
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
