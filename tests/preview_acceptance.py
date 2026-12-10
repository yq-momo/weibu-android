"""Real HTTP browser acceptance, no bridge or real AI credentials."""
import json, os, shutil, sys, tempfile, threading, traceback
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'modules')]
from gateway import GatewayBusiness, init_db
from server import make_server
from private_preview_server import copy_empty_seed

OUT = Path(os.environ.get('WEIBU_PREVIEW_OUT', str(ROOT/'preview-evidence'))).resolve()
OUT.mkdir(parents=True, exist_ok=True)
report = {'commit': os.environ.get('GITHUB_SHA', 'local'), 'mode': 'real HTTP + disposable SQLite; AI unconfigured', 'checks': [], 'errors': []}

def run(db):
    copy_empty_seed(db)
    init_db(db)
    b = GatewayBusiness(db)
    try:
        i = b.command('createItem', {'title':'预览测试事项'}, 'preview-i', b.rev())['itemId']
        a = b.command('createAction', {'itemId':i,'title':'预览测试行动','minutes':25}, 'preview-a', b.rev())['actionId']
        b.command('schedule', {'day':b.today(),'actionIds':[a],'baseline':True}, 'preview-s', b.rev())
        b.command('createItem', {'title':'预览待定事项','status':'suspended'}, 'preview-hold', b.rev())
    finally:
        b.c.close()
    server = make_server(db, model=None, config_path=None, release_channel='')
    origin = f'http://127.0.0.1:{server.server_port}'
    url = origin+'/?session='+server.token
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                context = browser.new_context(viewport={'width':390,'height':844}, device_scale_factor=2,
                    is_mobile=True, has_touch=True, locale='zh-CN', timezone_id='Asia/Shanghai',
                    record_video_dir=str(OUT/'video'), record_video_size={'width':390,'height':844})
                context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                context.tracing.start(screenshots=True, snapshots=True, sources=False)
                page = context.new_page()
                page.set_default_timeout(10000)
                page.on('pageerror', lambda err: report['errors'].append(str(err).replace(server.token,'[session]')))
                def snap(name):
                    page.screenshot(path=str(OUT/(name+'.png')), animations='disabled')
                def check(name):
                    report['checks'].append(name)
                    print('PASS', name, flush=True)
                edit = page.locator(f'[data-edit="{a}"]')
                mark = page.locator(f'[data-check="{a}"]')
                try:
                    response = page.goto(url, wait_until='load')
                    assert response and response.ok, 'HTTP navigation failed'
                    expect(edit).to_be_visible()
                    snap('01-today')
                    check('real HTTP initial projection')
                    edit.dblclick()
                    page.locator('#editTitle').fill('预览编辑后的行动')
                    page.locator('#editMin').fill('35')
                    snap('02-edit')
                    with page.expect_response(lambda r: r.url.endswith('/api/command') and r.request.method=='POST') as event:
                        page.locator('#saveEdit').click()
                    assert event.value.ok, 'edit API failed'
                    expect(edit).to_contain_text('预览编辑后的行动')
                    b = GatewayBusiness(db)
                    try:
                        assert b.one('actions',a)['title']=='预览编辑后的行动'
                        assert b.one('actions',a)['estimated_minutes']==35
                    finally:
                        b.c.close()
                    check('UI edit -> actual SQLite')
                    mark.click()
                    expect(mark).to_have_attribute('aria-pressed','true')
                    b = GatewayBusiness(db)
                    try:
                        assert b.one('actions',a)['status']=='completed'
                        events=b.rows("SELECT id FROM execution_events WHERE action_id=? AND kind='completed'",(a,))
                        assert len(events)==1
                        completed_id=events[0]['id']
                    finally: b.c.close()
                    snap('03-completed')
                    page.reload()
                    expect(mark).to_have_attribute('aria-pressed','true')
                    mark.click()
                    expect(mark).to_have_attribute('aria-pressed','false')
                    page.reload()
                    expect(mark).to_have_attribute('aria-pressed','false')
                    b = GatewayBusiness(db)
                    try:
                        assert b.one('actions',a)['status']=='pending'
                        events=b.rows("SELECT reverses_event_id FROM execution_events WHERE action_id=? AND kind='undone'",(a,))
                        assert len(events)==1 and events[0]['reverses_event_id']==completed_id
                    finally: b.c.close()
                    check('complete / refresh / undo / refresh; SQLite status and reversal event verified')
                    for nav, name in [('plan','04-plan'), ('growth','05-growth')]:
                        button = page.locator(f'[data-nav="{nav}"]')
                        button.click()
                        expect(button).to_have_attribute('aria-current','page')
                        snap(name)
                        check('navigation '+nav)
                    page.locator('#settings').click()
                    page.locator('[data-set="feedback"]').click()
                    expect(page.locator('#feedbackText')).to_be_visible()
                    snap('06-feedback')
                    page.locator('#feedbackText').fill('仅用于自动化验收的虚构反馈')
                    page.locator('#saveFeedback').click()
                    expect(page.locator('#feedbackRecords')).to_contain_text('仅用于自动化验收的虚构反馈')
                    snap('07-feedback-saved')
                    b = GatewayBusiness(db)
                    try:
                        assert b.c.execute('SELECT count(*) FROM product_feedback WHERE text=?',('仅用于自动化验收的虚构反馈',)).fetchone()[0]==1
                    finally: b.c.close()
                    check('feedback persisted through actual HTTP and SQLite')
                    assert not report['errors'], 'browser JavaScript errors'
                except Exception:
                    try: snap('failure')
                    except Exception: pass
                    raise
                finally:
                    try: context.tracing.stop(path=str(OUT/'trace.zip'))
                    finally: context.close()
            finally: browser.close()
    finally:
        server.shutdown()
        server.server_close()

if __name__ == '__main__':
    try:
        with tempfile.TemporaryDirectory(prefix='weibu-preview-') as td:
            run(Path(td)/'preview.sqlite')
        report['result'] = 'passed'
    except Exception as exc:
        report['result'] = 'failed'
        # Avoid writing ephemeral session URLs to evidence logs.
        report['failure'] = type(exc).__name__
        raise SystemExit('Preview failed: '+type(exc).__name__+'; see screenshots and trace')
    finally:
        (OUT/'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
