"""Real loopback + disposable SQLite. Exercise touch, keyboard, delays and empty states.

Run with Python 3.13, tzdata and Playwright. No configured or external model.
"""
import datetime as dt
import json
import os
import re
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
from contextlib import closing, contextmanager

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'modules')]
from gateway import GatewayBusiness
from growth import SERIES
from preview_fixtures import build_fixture
from server import make_server
from weekday_fixture import build_week


def fixture(db):
    data = build_week(db)
    b = GatewayBusiness(db)

    def write(kind, **fields):
        return b.command(kind, fields, f'cases-{b.rev()}', b.rev())

    try:
        data['note'] = ' 第 1 行\n第 2 行  '
        data['criterion'] = '  挑选 6 张原片  '
        write('editAction', actionId=data['edit'], note=data['note'], completionCriterion=data['criterion'])
        group = b.one('actions', data['edit'])['item_id']
        ids = [write('createAction', title=title, itemId=group)['actionId']
               for title in ('整理文件夹', '备份原片')]
        data['pair'] = ids
        write('schedule', day=b.today(), actionIds=ids)
        tomorrow = dt.date.fromisoformat(b.today()) + dt.timedelta(days=1)
        data['tomorrow'] = tomorrow.isoformat()
        for index in range(6):
            action = write('createAction', title=f'小组练习 {index + 1}', itemId=group)['actionId']
            write('schedule', day=data['tomorrow'], actionIds=[action])
        fourth = (tomorrow + dt.timedelta(days=2)).isoformat()
        other = write('createItem', title='露台种植')['itemId']
        # Exercise the real proposal boundary with a scripted fixture, not a model.
        request, _, _ = b.save_input({'text': '第四天再看进度', 'expectedRevision': b.rev()})
        job = b.claim(request['jobId'])
        directions = [(group, '确定影集顺序'), (other, '准备花盆和土')]
        b.commit_proposal(job, {
            'commands': [{'type': 'setDirection', 'payload': {'day': fourth, 'itemId': item, 'text': text}}
                         for item, text in directions],
            'reply': '已记下两个方向。', 'reason': '合成测试',
        })
        active = [(d['itemId'], d['text']) for d in b.projection()['directions'] if d['date'] == fourth]
        assert all(active.count(pair) == 1 for pair in directions)
        assert (group, '看样片，定下影集的色调') not in active
        return data
    finally:
        b.c.close()


def rows(db, sql, args=()):
    with closing(sqlite3.connect(db)) as connection:
        return connection.execute(sql, args).fetchall()


class Network:
    """Delay specific requests until the next user action. All writes still use the real server."""

    def __init__(self, origin):
        self.origin = origin
        self.on_hold = self.delayed = self.fail_next = None
        self.writes = []
        self.messages = []
        self.foreign = []

    def route(self, route):
        request = route.request
        if not request.url.startswith(self.origin + '/'):
            self.foreign.append(request.resource_type)
            route.abort()
            return
        path = request.url[len(self.origin):]
        if path == '/api/command':
            self.writes.append(request.post_data_json)
        if path == '/api/chat-submit':
            self.messages.append(request.post_data_json)
        if self.delayed == path:
            self.delayed = None
            self.on_hold = route
        elif self.fail_next == path:
            self.fail_next = None
            route.fulfill(status=503, json={'error': '暂时无法读取'})
        else:
            route.continue_()

    def resume(self):
        assert self.on_hold is not None
        self.on_hold.continue_()
        self.on_hold = None


@contextmanager
def session(browser, db, width, height, empty=False, *, model=None):
    server = make_server(db, model=model, config_path=None, release_channel='')
    origin = f'http://127.0.0.1:{server.server_port}'
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    ctx = browser.new_context(viewport={'width': width, 'height': height}, has_touch=True, is_mobile=True,
                              locale='zh-CN', timezone_id='Asia/Shanghai',
                              reduced_motion='reduce' if width == 320 else 'no-preference')
    if width == 320:
        # These APIs are missing in the Android 11 emulator's WebView 83.
        # Exercise fallbacks in CI as well as testing the shipped APK separately.
        ctx.add_init_script("""
            delete Element.prototype.replaceChildren;
            delete HTMLElement.prototype.inert;
            delete String.prototype.replaceAll;
            delete Array.prototype.at;
            delete Object.hasOwn;
            delete window.structuredClone;
            delete Crypto.prototype.randomUUID;
        """)
    network = Network(origin)
    ctx.route('**/*', network.route)
    page = ctx.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error).replace(server.token, '[session]')))
    if empty:
        network.fail_next = '/api/state'
    try:
        try:
            response = page.goto(f'{origin}/?session={server.token}')
        except Exception as exc:
            # Playwright includes the complete session URL in navigation errors.
            raise RuntimeError(str(exc).replace(server.token, '[session]')) from None
        policy = response.headers.get('content-security-policy', '')
        assert 'script-src' in policy and "'unsafe-eval'" not in policy, policy
        yield page, network
        assert not errors, errors
        assert not network.foreign, network.foreign
    finally:
        ctx.close()
        server.shutdown()
        server.server_close()
        thread.join(5)


def aligned(page):
    # A transform can change a parent’s scrollWidth without moving the viewport.
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.evaluate("""() => Promise.all(document.getAnimations()
      .filter(a => a.effect.getComputedTiming().endTime < 500)
      .map(a => a.finished.catch(() => {})))""")
    problems = page.evaluate("""() => {
      const selectors = 'main,#page,.sheet,.panelbody,.plan-page,.task-info,.pool-content,.messages,.task,.settings-row,.plan-card-title';
      return [...document.querySelectorAll(selectors)]
        .filter(n => n.clientWidth && n.scrollWidth - n.clientWidth > 1)
        .map(n => [n.className, n.scrollWidth, n.clientWidth]);
    }""")
    assert not problems, problems
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')


def short_screen(page):
    portrait = page.viewport_size
    page.set_viewport_size({'width': 568, 'height': 320})
    assert page.locator('.landing').evaluate("""scene => {
        const row = document.querySelector('.task').getBoundingClientRect();
        return row.left >= scene.getBoundingClientRect().right - 1 &&
               row.top >= 0 && row.bottom <= document.querySelector('#nav').getBoundingClientRect().top;
    }""")
    page.locator('[data-nav=plan]').tap()
    event = page.locator('.calendar-times .event-info').first
    event.scroll_into_view_if_needed()
    assert event.evaluate("""event => {
        const row = event.getBoundingClientRect();
        return row.top >= 0 && row.bottom <= document.querySelector('#nav').getBoundingClientRect().top;
    }""")
    page.locator('[data-nav=today]').tap()
    page.set_viewport_size(portrait)
    page.evaluate("document.documentElement.style.fontSize = '140%'")
    page.locator('#fab').tap()
    quick = page.locator('[data-quick]')
    expect(quick).to_have_count(4)
    # Check the space between actual labels, independent of whether they share a row.
    assert quick.evaluate_all("""buttons => {
        const bounds = buttons.map(button => {
            const label = document.createRange();
            label.selectNodeContents(button.lastChild);
            return label.getBoundingClientRect();
        });
        return bounds.every((box, i) => box.width > 0 && box.left >= 0 && box.right <= innerWidth &&
            (!i || box.top >= bounds[i-1].bottom || box.left >= bounds[i-1].right + 8));
    }""")
    page.locator('#closeChat').tap()
    page.evaluate("document.documentElement.style.removeProperty('font-size')")
    print('PASS first event above landscape navigation and readable chat shortcuts at 140% text')


def large_text(page, data):
    # Page text enlargement in Chromium. Android's system text scale is tested separately.
    at = page.locator
    target = at(f'.task[data-ref="{data["edit"]}"]')
    target.locator('summary').tap()
    at('#fab').press('Shift+Enter')
    expect(target.locator('.task-detail-body')).to_be_visible()
    target.tap()
    for scale in ('130%', '200%'):
        page.evaluate("size => document.documentElement.style.fontSize = size", scale)
        aligned(page)
        expect(target.locator('[data-detail-edit]')).to_be_hidden()
        expect(at('#cancel-selection')).to_be_visible()
        assert at('#cancel-selection').evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    at('[data-nav="plan"]').tap()
    for scale in ('130%', '200%'):
        page.evaluate("size => document.documentElement.style.fontSize = size", scale)
        aligned(page)
        assert at('.calendar-times .event-info').first.evaluate("""event => {
          const time = event.querySelector('time').getBoundingClientRect();
          const copy = event.querySelector('.event-copy').getBoundingClientRect();
          return copy.top >= time.bottom - 1 || copy.left >= time.right - 1;
        }""")
        expect(at('.calendar-times [data-check]')).to_have_count(0)
    page.keyboard.press('Escape')
    aligned(page)
    assert at('.switcher button, .dates button').evaluate_all("""buttons => buttons.every(b =>
        b.scrollHeight <= b.clientHeight + 1 && b.scrollWidth <= b.clientWidth + 1)""")
    at('[data-view="matrix"]').tap()
    aligned(page)
    assert at('.matrix-date small').evaluate_all("""labels => labels.length > 0 &&
        labels.every(n => n.offsetWidth < n.closest('th').clientWidth)""")
    page.evaluate("document.documentElement.style.removeProperty('font-size')")
    at('[data-view="day"]').tap()
    at('[data-nav="today"]').tap()
    print('PASS expanded selection, schedule, calendar, matrix with 130% / 200% page text')


def editor(page, network, db, data):
    at = page.locator
    subject = data['edit']
    expect(at(f'[data-edit="{data["done"]}"]')).to_have_count(0)
    expect(at('.today-events, .event-info')).to_have_count(0)
    target = at(f'[data-edit="{subject}"]')
    target.dblclick()
    expect(at('#saveEdit')).to_be_disabled()
    expect(at('.task').filter(has=target).locator('.plan-card-extra')).to_have_js_property('open', False)
    if page.viewport_size['width'] == 320:
        # Simulate an old accessibility service activating a background control.
        page.evaluate("document.querySelector('[data-nav=plan]').click()")
        expect(at('[data-nav=today]')).to_have_attribute('aria-current', 'page')
    at('#editTitle').fill('  ')
    at('#saveEdit').click()
    expect(at('#titleError')).to_be_visible()
    at('#editTitle').fill('取消这次编辑')
    for invalid in ('0', '-4', '1.5', '9007199254740992'):
        at('#editMin').fill(invalid)
        at('#saveEdit').click()
        expect(at('#minError')).to_be_visible()
    page.keyboard.press('Escape')
    expect(at('#editWarning')).to_be_visible()
    # A sticky warning once covered the note field entirely on the narrow WebView.
    overlap = at('#editWarning').evaluate("""warning => {
      const body = document.querySelector('.edit-body');
      for (const fraction of [0, 0.5, 1]) {
        body.scrollTop = fraction * (body.scrollHeight - body.clientHeight);
        const frame = body.getBoundingClientRect(), alert = warning.getBoundingClientRect();
        if (alert.top < 0 || alert.bottom > innerHeight + 1) return 'warning clipped';
        for (const input of body.querySelectorAll('input, textarea, button')) {
          const box = input.getBoundingClientRect();
          const height = Math.min(frame.bottom, alert.bottom, box.bottom) -
                         Math.max(frame.top, alert.top, box.top);
          if (height > 1 && box.left < alert.right && box.right > alert.left)
            return {field: input.id || input.textContent, height};
        }
      }
      return null;
    }""")
    assert overlap is None, overlap
    expect(at('#editNote')).to_be_in_viewport()
    print('PASS unsaved warning leaves editor fields reachable throughout scrolling')
    at('#cancel').tap()
    expect(at('#sheet')).not_to_be_visible()
    expect(at('#sheet')).to_be_empty()
    expect(at('#app')).not_to_have_attribute('aria-hidden', 'true')
    assert page.evaluate("!document.querySelector('#app').inert && !window.weibuBack()")
    assert not network.writes
    target.dblclick()
    at('#editTitle').fill('整理老街的 6 张原片')
    aligned(page)
    network.delayed = '/api/command'
    with page.expect_request('**/api/command'):
        at('#saveEdit').tap()
    expect(at('#cancel')).to_be_disabled()
    page.keyboard.press('Escape')
    expect(at('#editTitle')).to_be_visible()
    network.resume()
    expect(target).to_have_text('整理老街的 6 张原片')
    payload = network.writes[-1]
    assert set(payload) == {'type', 'actionId', 'title', 'opId', 'expectedRevision'}
    assert rows(db, 'SELECT note,completion_criterion FROM actions WHERE id=?', (subject,)) == [
        (data['note'], data['criterion'])]
    print('PASS edit changed fields only, whitespace, invalid minutes, cancel, dirty back, delayed save')


def award_art(page):
    # The illustration is an index into existing rules, never a new unlock condition.
    artwork = page.evaluate("""() => {
      const tile = (kind, level) => {
        const container = document.createElement('div');
        container.innerHTML = growthMedal(kind, level);
        return container.firstElementChild.style.backgroundPosition;
      };
      const series = achievementSeries.map(s => [
        s.id, s.levels.map(([threshold, name], i) => [threshold, name, tile(s.id, i+1)])
      ]);
      return {series, neutral:tile('default',1), awards:businessSnapshot.achievements};
    }""")
    tiles = {artwork['neutral']}
    assert {kind for kind, levels in artwork['series']} == set(SERIES)
    for kind, levels in artwork['series']:
        assert [(n, name) for n, name, tile in levels] == SERIES[kind]
        for _, _, tile in levels:
            assert tile and tile not in tiles
            tiles.add(tile)
    assert len(tiles) == 18
    cards = page.locator('.collection-item')
    expect(cards).to_have_count(len(artwork['awards']))
    cards.last.tap()
    expect(cards.last).to_have_attribute('aria-pressed', 'true')
    page.locator('.open-piece .turn-medal').tap()
    proof = page.locator('.open-piece .collection-fact')
    expect(proof).to_be_visible()
    assert any(item['evidence'] in proof.inner_text() for item in artwork['awards'])
    expect(page.locator('.open-piece .turn-medal')).to_have_attribute('aria-pressed', 'true')
    print('PASS 17 distinct achievement images and neutral sprout, earned evidence only')


def completion(page, network, db, data):
    at = page.locator
    first, second = data['pair']
    leaf = at('.landing [data-boat]')
    expect(leaf).to_have_count(1)
    for subject, count in ((second, 1), (first, 2), (second, 1)):
        button = at(f'[data-check="{subject}"]')
        before = button.get_attribute('aria-pressed')
        button.tap()
        expect(button).to_have_attribute('aria-pressed', 'false' if before == 'true' else 'true')
        expect(leaf).to_have_count(count)
    assert rows(db, 'SELECT status FROM actions WHERE id=?', (second,)) == [('pending',)]
    expect(at('.vine-svg .same-unit')).to_have_count(1)
    at('[data-nav="growth"]').tap()
    expect(at('[data-grow-day="6"] [data-action-leaf]')).to_have_count(1)
    at('[data-grow-day="6"]').press('Enter')
    expect(at('.letter-facts')).to_contain_text('完成 1 个行动单元')
    expect(at('[data-grow-day="6"]')).to_have_attribute('aria-pressed', 'true')
    at('#close').tap()
    expect(at('#daydetail')).to_be_hidden()
    award_art(page)
    expect(at('.growth-pref')).to_be_visible()
    expect(at('.preference-origin')).to_have_text('你说过')
    expect(at('.read-together')).not_to_contain_text('user_stated')
    at('[data-nav="today"]').tap()
    network.delayed = '/api/command'
    subject = data['edit']
    with page.expect_request('**/api/command'):
        at(f'[data-check="{subject}"]').tap()
    at('[data-nav="plan"]').tap()
    expect(at(f'.ordered [data-edit="{subject}"]')).to_have_count(1)
    network.resume()
    expect(at(f'.ordered [data-edit="{subject}"]')).to_have_count(0)
    expect(at(f'.ordered[data-ref="{subject}"] .done-text')).to_be_visible()
    assert rows(db, 'SELECT status FROM actions WHERE id=?', (subject,)) == [('completed',)]
    print('PASS one leaf per unit, undo, growth, command response while changing tabs')


def pan(page, locator, direction=-1, distance=0.52):
    """Dispatch a finger across the visible strip, with no application hooks."""
    box = locator.bounding_box()
    assert box
    lo = max(box['y'], page.locator('.switcher').bounding_box()['height'] if page.locator('.switcher').count() else 0)
    hi = min(box['y']+box['height'], page.locator('#nav').bounding_box()['y'])
    assert hi-lo > 15
    cdp = page.context.new_cdp_session(page)
    try:
        for i in range(10):
            point = {'x':box['x']+box['width']*(.5+(i/9-.5)*direction*distance),
                     'y':(lo+hi)/2, 'id':3}
            cdp.send('Input.dispatchTouchEvent', {'type':'touchMove' if i else 'touchStart','touchPoints':[point]})
            page.wait_for_timeout(18)
        cdp.send('Input.dispatchTouchEvent', {'type':'touchEnd','touchPoints':[]})
    finally:
        cdp.detach()


def planning(page, data, db, width):
    at = page.locator
    at('[data-day="3"]').tap()
    for phrase in ('确定影集顺序', '准备花盆和土'):
        expect(at('.day-direction')).to_contain_text(phrase)
    expect(at('[data-week], .date-dot, .switcher h1')).to_have_count(0)
    pan(page, at('.dates'))
    expect(at('[data-day="10"]')).to_have_attribute('aria-pressed', 'true')
    pan(page, at('.dates'), 1)
    expect(at('[data-day="3"]')).to_have_attribute('aria-pressed', 'true')
    at('[data-day="3"]').press('PageDown')
    expect(at('[data-day="10"]')).to_be_focused()
    at('[data-day="7"]').tap()
    expect(at('[data-day="7"]')).to_have_attribute('aria-pressed', 'true')
    at('[data-return-today]').tap()
    expect(at('[data-day="0"]')).to_have_attribute('aria-pressed', 'true')
    aligned(page)
    at('[data-view="matrix"]').tap()
    for phrase in ('确定影集顺序', '准备花盆和土'):
        expect(at('.matrix')).to_contain_text(phrase)
    # The fourth subject only exists in a remote direction.
    expect(at('.matrix-group')).to_have_count(4)
    expect(at('.matrix-group')).to_contain_text(['街巷影集','周末读书会','露台种植','独立行动'])
    expect(at('.matrix-navigation, .matrix-action [data-trail]')).to_have_count(0)
    matrix = at('.matrix-scroll')
    assert matrix.evaluate('el=>el.scrollLeft<1 && el.scrollWidth>el.clientWidth')
    pan(page,matrix)
    expect(at('.matrix-position')).not_to_contain_text('事项 1–',timeout=8000)
    assert matrix.evaluate('el => el.scrollLeft') > 1
    matrix.press('End')
    expect(at('.matrix-position')).to_contain_text('4 / 4',timeout=8000)
    expect(matrix).to_have_js_property('scrollLeft',matrix.evaluate('el=>el.scrollWidth-el.clientWidth'))
    matrix.press('Home')
    expect(at('.matrix-position')).to_contain_text('事项 1–',timeout=8000)
    expect(matrix).to_have_js_property('scrollLeft',0)
    assert matrix.evaluate('el => el.scrollLeft') < 1
    matrix.press('ArrowRight')
    expect(at('.matrix-position')).to_contain_text('事项 2–',timeout=8000)
    matrix.press('ArrowLeft')
    expect(at('.matrix-position')).to_contain_text('事项 1–',timeout=8000)
    aligned(page)
    at('[data-view="pool"]').tap()
    action = data['pending']
    at(f'[data-start="{action}"]').tap()
    date = at('#manualPlanDate')
    date.fill('2022-01-01')
    at('#manualPlanSave').tap()
    expect(at('#manualPlanError')).to_contain_text('今天')
    date.fill(data['tomorrow'])
    at('#manualPlanSave').tap()
    expect(at('#manualPlanError')).to_contain_text('8 个行动单元')
    date.fill(data['today'])
    at('#manualPlanSave').tap()
    expect(at(f'[data-start="{action}"]')).to_have_count(0)
    assert rows(db, 'SELECT COUNT(*) FROM plan_unit_actions WHERE action_id=? AND active=1', (action,)) == [(1,)]
    print('PASS multiple directions, week return, matrix scrolling, past and full dates blocked, schedule committed')


def conversation(page, network, db, data):
    at = page.locator
    at('[data-nav="today"]').tap()
    at('#fab').press('Shift+Enter')
    expect(at('#fab')).to_have_attribute('aria-pressed', 'true')
    target = at(f'.task[data-ref="{data["edit"]}"]')
    expect(target).to_have_accessible_name(re.compile(r'^引用 '))
    expect(target.get_by_role('button')).to_have_count(0)
    at('[data-nav="plan"]').tap()
    at('[data-view="day"]').tap()
    at('[data-day="0"]').tap()
    at('.calendar-times [data-ref]').first.tap()
    at('[data-nav="today"]').tap()
    # Selection deliberately routes this physical hit to the containing action.
    check = at(f'.task[data-ref="{data["edit"]}"] .ref-indicator')
    check.scroll_into_view_if_needed()
    box = check.bounding_box()
    page.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    expect(at('#fab .seed-count')).to_have_text('2')
    expect(at('#fab .seed-target')).to_be_hidden()
    expect(at('#fab .seed-confirm')).to_be_visible()
    assert rows(db, 'SELECT status FROM actions WHERE id=?', (data['edit'],)) == [('completed',)]
    at('[data-nav="plan"]').tap()
    at('[data-view="day"]').tap()
    at('.day-reference').tap()
    at('#fab').tap()
    expect(at('#refs .chip')).to_have_count(3)
    refs = page.get_by_role('group', name='引用对象', exact=True)
    expect(refs.get_by_role('button', name=re.compile('^移除引用'))).to_have_count(3)
    labels = refs.locator('button.ref-label')
    expect(labels).to_have_count(3)
    labels.nth(1).tap()
    expect(labels.nth(1)).to_have_attribute('aria-expanded', 'true')
    labels.first.tap()
    expect(labels.nth(1)).to_have_attribute('aria-expanded', 'false')
    expect(labels.first).to_have_attribute('aria-expanded', 'true')
    labels.first.tap()
    expect(refs.locator('[aria-expanded=true]')).to_have_count(0)
    shortcuts = page.get_by_role('group', name='常用表达', exact=True)
    expect(shortcuts.get_by_role('button')).to_have_count(4)
    at('#input').fill('这天的安排怎么样？')
    at('#closeChat').tap()
    at('#fab').tap()
    expect(at('#input')).to_have_value('这天的安排怎么样？')
    expect(at('#refs .chip')).to_have_count(3)
    with page.expect_response('**/api/chat-submit') as response:
        at('#send').tap()
    assert response.value.ok
    expect(at('#refs .chip')).to_have_count(0)
    with page.expect_response('**/api/chat-submit') as response:
        at('#input').fill('  今天心情不错  ')
        at('#send').tap()
    assert response.value.ok
    assert [len(m['refs']) for m in network.messages] == [3, 0]
    assert [r['type'] for r in network.messages[0]['refs']] == ['event', 'action', 'date']
    saved = rows(db, """SELECT r.text,c.refs_json FROM chat_context c JOIN raw_inputs r ON c.input_id=r.id
                         WHERE r.text IN (?,?) ORDER BY r.rowid""", ('这天的安排怎么样？', '  今天心情不错  '))
    assert len(saved) == 2
    assert [r['type'] for r in json.loads(saved[0][1])] == ['calendar', 'action', 'day']
    assert json.loads(saved[1][1]) == []
    page.reload()
    at('#fab').tap()
    expect(at('.message-quote')).to_have_count(1)
    expect(at('.queue-status')).to_have_text(['已保存，等待配置 AI'] * 2)
    aligned(page)
    print('PASS cross-page references, draft, no accidental completion, ordinary follow-up, raw SQLite, reload')


def settings(page, network):
    at = page.locator
    at('#input').fill('待处理的草稿')
    at('#closeChat').tap()
    at('[data-nav="growth"]').tap()
    expect(at('.review-choices')).to_be_visible()
    at('[data-review-kind="task"]').tap()
    expect(at('#input')).to_have_value('待处理的草稿')
    at('#appendPrompt').tap()
    expect(at('#input')).to_have_value('待处理的草稿\n我想复盘一件事情的处理过程。')
    at('#closeChat').tap()
    at('#settings').tap()
    expect(at('[data-set="connection"] small')).to_have_text('未配置')
    expect(at('[data-set="connection"]')).to_have_accessible_name('AI 连接 未配置')
    network.delayed = '/api/model-config'
    with page.expect_request('**/api/model-config'):
        at('[data-set="connection"]').tap()
    expect(at('#saveSetting')).to_be_disabled()
    at('#back').tap()
    at('[data-set="connection"]').tap()
    expect(at('#modelName')).to_be_enabled()
    at('#modelName').fill('demo-typed')
    stale = network.on_hold
    with page.expect_event('requestfinished', predicate=lambda req: req == stale.request):
        stale.fulfill(json={'model': 'late-read', 'configured': True, 'endpoint': 'https://example.invalid'})
    expect(at('#modelStatus')).to_contain_text('已修改', timeout=8000)
    expect(at('#modelName')).to_have_value('demo-typed')
    at('#testModel').tap()
    expect(at('#modelStatus')).to_contain_text('HTTPS')
    page.keyboard.press('Escape')
    expect(at('#modelName')).to_be_visible()
    at('#back').tap()
    at('[data-set="data"]').tap()
    expect(at('.data-panel')).to_contain_text('行动')
    at('#viewSuggestions').tap()
    expect(at('#feedbackText')).to_be_visible()
    page.keyboard.press('Escape')
    expect(at('.data-panel')).to_contain_text('行动')
    aligned(page)
    print('PASS review draft opt-in, delayed config discarded, validation before probe, dirty Back')


def settings_writes(page, network, db):
    at = page.locator
    at('#back').tap()
    at('[data-set="permissions"]').tap()
    item = at('[data-permission="planning"][data-mode="deny"]')
    expect(item).to_be_enabled()
    expect(at('#savePermissions')).to_be_disabled()
    item.press('Enter')
    expect(item).to_be_focused()
    page.keyboard.press('Escape')
    expect(at('#back')).to_have_text('取消')
    at('#back').tap()
    at('[data-set="permissions"]').tap()
    expect(item).to_have_attribute('aria-pressed', 'false')
    item.tap()
    network.delayed = '/api/ai-permissions'
    with page.expect_request('**/api/ai-permissions'):
        at('#savePermissions').tap()
    expect(at('#back')).to_be_disabled()
    page.keyboard.press('Escape')
    expect(at('#permissionStatus')).to_be_visible()
    network.resume()
    expect(at('#permissionStatus')).to_contain_text('已保存')
    expect(at('#savePermissions')).to_be_disabled()
    at('#back').tap()
    at('[data-set="feedback"]').tap()
    expect(at('#saveFeedback')).to_be_disabled()
    text = '\n' + '🌿' * 15999
    at('#feedbackText').fill(text + '超')
    expect(at('#feedbackLimit')).to_contain_text('16001')
    expect(at('#saveFeedback')).to_be_disabled()
    at('#feedbackText').fill(text)
    at('#back').tap()
    at('[data-set="feedback"]').tap()
    assert at('#feedbackText').input_value() == text
    expect(at('#feedbackStatus')).to_contain_text('0 条')
    network.delayed = '/api/product-feedback'
    with page.expect_request('**/api/product-feedback'):
        at('#saveFeedback').tap()
    expect(at('#back')).to_be_disabled()
    page.keyboard.press('Escape')
    expect(at('#saveFeedback')).to_be_disabled()
    network.resume()
    expect(at('#feedbackStatus')).to_contain_text('1 条')
    assert rows(db, 'SELECT text FROM product_feedback') == [(text,)]
    expect(at('#exportFeedback')).to_be_enabled()
    expect(at('#saveFeedback')).to_be_disabled()
    # Simulate only the Android document picker response, with the real HTTP export.
    page.evaluate("""() => { window.WeibuFiles = {
      saveFeedback(name, data) { window.lastFile = {name, data}; }
    }; }""")
    for outcome in ('已取消导出', '建议文件已保存', '文件写入失败，请重新导出'):
        at('#exportFeedback').tap()
        expect(at('#feedbackStatus')).to_contain_text('请选择文件保存位置')
        expect(at('#exportFeedback')).to_be_disabled()
        assert page.evaluate("lastFile.name.endsWith('.md') && lastFile.data.includes('🌿')")
        assert page.evaluate('message => weibuFeedbackExportResult(message)', outcome)
        expect(at('#feedbackStatus')).to_have_text(outcome + '。')
        expect(at('#exportFeedback')).to_be_enabled()
    at('#exportFeedback').tap()
    expect(at('#feedbackStatus')).to_contain_text('请选择文件保存位置')
    at('#close').tap()
    assert not page.evaluate("weibuFeedbackExportResult('已取消导出')")
    print('PASS native feedback bridge simulation, cancel/save/failure, stale receipt')
    at('#fab').tap()
    at('[data-quick="3"]').tap()
    expect(at('#feedbackStatus')).to_contain_text('1 条')
    at('#back').tap()
    expect(at('#input')).to_have_value('待处理的草稿\n我想复盘一件事情的处理过程。')
    print('PASS permissions focus, cancel, writing locks, feedback 16000/16001 Unicode, leading newline, chat return')


def empty_state(page):
    at = page.locator
    at('#retryData').tap()
    expect(at('.today-empty')).to_be_visible()
    at('[data-open-chat]').tap()
    expect(at('.chat-empty')).to_be_visible()
    at('.chat-empty [data-choose-refs]').tap()
    expect(at('#fab')).to_have_attribute('aria-pressed', 'true')
    page.keyboard.press('Escape')
    expect(at('#fab')).to_have_attribute('aria-pressed', 'false')
    expect(at('#input')).to_be_visible()
    at('#closeChat').tap()
    at('[data-nav="plan"]').tap()
    at('[data-day="1"]').tap()
    at('#fab').press('Shift+Enter')
    at('.day-reference').tap()
    at('#fab').tap()
    expect(at('#refs .chip')).to_have_count(1)
    at('#refs [data-remove]').tap()
    at('#closeChat').tap()
    at('[data-view="pool"]').tap()
    expect(at('.pool-empty')).to_be_visible()
    at('[data-nav="growth"]').tap()
    expect(at('[data-action-leaf]')).to_have_count(0)
    expect(at('.collection-item')).to_have_count(0)
    aligned(page)
    print('PASS failed initial read, retry, empty states, reference entry and exit')


def adapter_receipts(page):
    # A host can mount a different data source. Its failures must not import
    # a snapshot from the default local service, even if that service is live.
    result = page.evaluate("""async () => {
      const raw = await window.weibuDataAdapter.read();
      const revision = raw.revision + 1000;
      const ids = [];
      const adapter = {
        commands: ['complete'],
        read: async () => ({...raw, revision}),
        command: async cmd => { ids.push(cmd.opId); throw Error('lost receipt'); },
      };
      await window.weibuData.mount(adapter);
      const submit = () => commandBusiness('complete', {actionId: 'fixture'});
      const error = await submit().catch(e => e.message);
      const after = window.weibuData.revision();
      adapter.commandStatus = async opId => ({
        committed: opId === ids[0], state: {...raw, revision: revision + 1},
      });
      const confirmed = await submit().catch(() => false);
      return {error, unchanged: after === revision, confirmed,
              applied: window.weibuData.revision() === revision + 1};
    }""")
    assert result == {'error': 'lost receipt', 'unchanged': True, 'confirmed': True, 'applied': True}, result
    print('PASS adapter receipt isolation, same operation retry and confirmed revision')


def main():
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=os.getenv('CHROMIUM') or None)
        for width, height in ((320, 640), (390, 844)):
            print(f'Chromium {browser.version} / {width}x{height} / HTTP + SQLite / no provider')
            with tempfile.TemporaryDirectory() as tmp:
                db = Path(tmp) / 'week.sqlite'
                data = fixture(db)
                with session(browser, db, width, height) as (page, network):
                    short_screen(page)
                    large_text(page, data)
                    editor(page, network, db, data)
                    completion(page, network, db, data)
                    planning(page, data, db, width)
                    conversation(page, network, db, data)
                    settings(page, network)
                    settings_writes(page, network, db)
                empty = Path(tmp) / 'empty.sqlite'
                build_fixture(empty, 'empty')
                with session(browser, empty, width, height, empty=True) as (page, network):
                    empty_state(page)
                    adapter_receipts(page)
        browser.close()


if __name__ == '__main__':
    main()
