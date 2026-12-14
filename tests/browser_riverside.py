"""Journey across the day, order editor, river and two kinds of draft.

HTTP and SQLite are real. No external model. Use only disposable week fixtures.
"""
import json
import os
from pathlib import Path
import tempfile
import time
from contextlib import closing

from playwright.sync_api import expect, sync_playwright

from browser_week import GatewayBusiness, aligned, build_fixture, build_week, rows, session


def first_visit(page, net):
    at = page.locator
    expect(at('.first-note')).to_be_in_viewport()
    at('.first-note').tap()
    expect(at('#input')).to_be_focused()
    at('#input').fill('周末想去看展览')
    with page.expect_response('**/api/chat-submit') as got:
        at('#send').tap()
    assert got.value.ok
    expect(at('.queue-connect')).to_have_text('已保存，等待配置 AI')
    at('#input').fill('还有几张照片需要整理')
    at('.queue-connect').tap()
    expect(at('#modelName')).to_be_enabled()
    at('#back').tap()
    expect(at('#input')).to_have_value('还有几张照片需要整理')
    expect(at('.queue-connect')).to_be_visible()
    assert len(net.messages) == 1
    aligned(page)


def unmarked_day(page, net, db):
    # Manual scheduling may leave a day without a baseline. Give the action
    # its print, not an invented goal. One group earns exactly one boat.
    b = GatewayBusiness(db)
    with closing(b.c):
        def add(name, **args):
            return b.command(name, args, 'book-' + name, b.rev())

        item = add('createItem', title='整理读书笔记')['itemId']
        pair = add('decompose', itemId=item, actions=[
            {'title':'找到夹在书里的明信片'}, {'title':'抄下背面的日期'}])['actionIds']
        add('schedule', day=b.today(), actionIds=pair, baseline=False)
    page.reload()
    at = page.locator
    expect(at('.task')).to_have_count(2)
    expect(at('#today-heading')).to_have_text('今日行动')
    checks = at('[data-check]')
    checks.last.tap()
    expect(checks.last).to_have_attribute('aria-pressed','true')
    expect(at('[data-boat]')).to_have_count(0)
    expect(at('[data-letter]')).to_have_count(0)
    checks.first.tap()
    expect(at('.landing [data-boat]')).to_have_count(1)
    expect(at('.goal-seal')).to_have_count(0)
    at('[data-letter]').tap()
    expect(at('.letter-log button')).to_have_count(1)
    expect(at('.letter-log button')).to_contain_text('找到夹在书里的明信片、抄下背面的日期')
    expect(at('.goal-seal')).to_have_count(0)
    at('#close').tap()
    checks.last.tap()
    expect(checks.last).to_have_attribute('aria-pressed','false')
    expect(at('[data-boat]')).to_have_count(0)
    expect(at('[data-letter]')).to_have_count(0)
    assert len(net.messages) == 1


def short_screen(page, net):
    # On a 640x1280 / 320-dpi Android 11 emulator the two system bars take
    # 72 dp. WebView 83 exposes an offscreen edit button under the Plan tab
    # in its accessibility tree. Check the real hit without Playwright scroll.
    at = page.locator
    page.set_viewport_size({'width':320, 'height':568})
    row = at('.task').nth(1)
    row.locator('summary').tap()
    edit = row.locator('[data-detail-edit]')
    expect(edit).to_be_in_viewport(ratio=1)
    box = edit.bounding_box()
    page.touchscreen.tap(box['x'] + box['width']/2, box['y'] + box['height']/2)
    expect(at('#cancel')).to_be_visible()
    at('#cancel').tap()
    expect(at('[data-nav=today]')).to_have_attribute('aria-current','page')
    assert not net.writes
    page.set_viewport_size({'width':320, 'height':640})
    page.reload()
    expect(at('.task')).to_have_count(5)


def skim(page, area, left_to_right):
    """Start on a child of the strip, then cross several dates or instants."""
    area.scroll_into_view_if_needed()
    box = area.bounding_box()
    devtools = page.context.new_cdp_session(page)
    try:
        for k in range(10):
            offset = (k + 0.5) / 10
            devtools.send('Input.dispatchTouchEvent', {
                'type': 'touchMove' if k else 'touchStart',
                'touchPoints': [{
                    'x': box['x'] + box['width'] * (offset if left_to_right else 1 - offset),
                    'y': box['y'] + box['height'] * .54,
                }]
            })
        devtools.send('Input.dispatchTouchEvent', {'type':'touchEnd', 'touchPoints':[]})
    finally:
        devtools.detach()


def direct_pointer(page, units):
    src = units.nth(1).locator('.plan-card-title').first
    dst = units.nth(2).locator('.plan-card-title').first
    dst.scroll_into_view_if_needed()
    a, b = src.bounding_box(), dst.bounding_box()
    x = a['x'] + a['width'] / 2
    page.mouse.move(x,a['y']+a['height']/2)
    page.mouse.down()
    try:
        page.mouse.move(x,b['y']+b['height']/2,steps=4)
        expect(page.locator('.order-notice')).to_have_text('移到第 3 位')
    finally:
        page.mouse.up()
    expect(page.locator('.order-notice,.plan-unit.lifted')).to_have_count(0)
    expect(units.locator('details[open]')).to_have_count(0)


def finger_scroll(page):
    # A direct swipe over the title on a short screen must scroll immediately.
    main = page.locator('main')
    main.evaluate('el => { el.scrollTop = 0 }')
    title = page.locator('.plan-unit').nth(1).locator('.plan-card-title').first
    box = title.bounding_box()
    x, y = box['x'] + box['width']/2, box['y'] + box['height']/2
    assert 90 < y < main.bounding_box()['height'] + main.bounding_box()['y']
    devtools = page.context.new_cdp_session(page)
    try:
        for i in range(5):
            devtools.send('Input.dispatchTouchEvent', {
                'type':'touchMove' if i else 'touchStart', 'touchPoints':[{'x':x,'y':y-20*i}],
            })
        # Hold the finger still at the end. An artificial high-speed fling
        # consumes the next tap to stop the list in Chromium.
        page.wait_for_timeout(170)
        devtools.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
        page.wait_for_function("document.querySelector('main').scrollTop > 10")
        page.wait_for_timeout(240)
        expect(page.locator('.lifted,.order-notice,.plan-unit details[open]')).to_have_count(0)
    finally:
        devtools.detach()


def pull(page, start, finish, *, body=False, cancel=False, jitter=False, overrun=False, immediate=False):
    # Real touch events exercise long press, cancellation and release. Neither
    # calling saveOrder() nor synthetic mouse drag would exercise touch-action.
    devtools = page.context.new_cdp_session(page)
    units = page.locator('.plan-unit')
    src, dst = units.nth(start), units.nth(finish)
    if not immediate:
        src.scroll_into_view_if_needed()
        dst.scroll_into_view_if_needed()
        aligned(page)
    pick = src.locator('.plan-card-title' if body else '[data-grip]').first.bounding_box()
    row, target = src.bounding_box(), dst.bounding_box()
    x, y = pick['x'] + pick['width']/2, pick['y'] + pick['height']/2
    dy = target['y'] + target['height']/2 - row['y'] - row['height']/2
    if overrun:
        dy = target['y'] + target['height'] + 10 - y
    assert y > 0 and y + dy < page.viewport_size['height']

    def touch(phase, fraction=0):
        points = [] if phase in ('End','Cancel') else [{'x':x, 'y':y + dy*fraction}]
        devtools.send('Input.dispatchTouchEvent', {'type':'touch'+phase, 'touchPoints':points})

    try:
        touch('Start')
        if jitter:
            touch('Move', 8/dy)
        if body:
            expect(src).to_have_class('plan-unit adjustable lifted')
        for i in range(1,8):
            touch('Move', i/7)
        expect(page.locator('.order-notice')).to_be_visible()
        # The temporary numbers should agree with the landing hint, even
        # though the underlying slots must stay put until the server replies.
        src_num, dst_num = src.locator('[data-grip] span'), dst.locator('[data-grip] span')
        same_band = src.evaluate('(el, other) => el.parentNode === other.parentNode', dst.element_handle())
        expect(src_num).to_have_text(f'{1+(finish if same_band else start):02d}')
        expect(dst_num).to_have_text(f'{1+(start if same_band else finish):02d}')
        touch('Cancel' if cancel else 'End')
        expect(page.locator('.order-notice')).to_have_count(0)
        expect(page.locator('.lifted')).to_have_count(0)
        if cancel or not same_band:
            expect(src_num).to_have_text(f'{start+1:02d}')
            expect(dst_num).to_have_text(f'{finish+1:02d}')
    finally:
        devtools.detach()


def delayed_contact(page, mode, previous_end=0):
    """An Android WebView may receive down and the first large move in one batch."""
    units = page.locator('.plan-unit')
    units.nth(1).evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
    aligned(page)
    a, b = [units.nth(i).locator('.plan-card-title').first.bounding_box() for i in (1, 2)]
    x = a['x'] + a['width'] * .31
    y, target = [r['y'] + r['height'] / 2 for r in (a, b)]
    assert 0 < y < target < page.viewport_size['height'] - 61
    cdp = page.context.new_cdp_session(page)
    # Observe the actual browser input, including a native cancellation.
    # Keep only coarse timing, the test row and the scroll offset.
    trace = page.evaluate_handle("""() => {
        const events = [], monitor = new AbortController();
        for (const name of ['pointerdown','pointermove','pointercancel','pointerup']) {
            addEventListener(name, e => events.push([name, Math.round(e.timeStamp),
                Math.round(e.clientY), e.target.closest?.('[data-slot]')?.dataset.slot,
                document.querySelector('main').scrollTop]), {capture:true, signal:monitor.signal});
        }
        return {events, stop:() => monitor.abort()};
    }""")
    # The input carries the original contact times. Do not wait for the
    # page's 300 ms timer or trigger the drag handler from the test.
    # Do not backdate a press into the previous gesture when running
    # several independent batches on the same touch device.
    remaining = previous_end - (time.time() - .95)
    if remaining > 0:
        page.wait_for_timeout(remaining * 1000 + 1)
    start = time.time() - .95

    def send(phase, delay, position=None):
        points = [] if position is None else [{'x': x, 'y': position, 'id': 1}]
        cdp.send('Input.dispatchTouchEvent', {
            'type': 'touch' + phase, 'touchPoints': points, 'timestamp': start + delay,
        })

    try:
        send('Start', 0, y)
        if mode == 'scroll':
            # The timer has fired, but the first physical move actually
            # preceded it. Never treat this queued swipe as a reorder.
            expect(page.locator('.plan-unit.lifted')).to_have_count(1)
        if mode == 'drift':
            send('Move', .063, y + 4)
        send('Move', .034 if mode == 'scroll' else .536, target)
        if mode == 'scroll':
            expect(page.locator('.plan-unit.lifted')).to_have_count(0)
        else:
            expect(page.locator('.order-notice')).to_have_text('移到第 3 位')
            expect(page.locator('#toast.on[data-origin="order-interrupted"]')).to_have_count(0)
        if mode == 'scroll':
            # End with the finger at rest. Otherwise the next contact can
            # be consumed by Chromium to stop the inertial scroll.
            page.wait_for_timeout(180)
            send('End', .260)
            page.wait_for_timeout(240)
        elif mode == 'cancel':
            send('Cancel', .751)
            expect(page.locator('#toast')).to_contain_text('拖动中断')
        else:
            send('End', .751)
        expect(page.locator('.lifted,.order-notice')).to_have_count(0)
        events = trace.evaluate('t => t.events')
        assert events and events[0][0] == 'pointerdown' and events[0][3] == '1', events
        moves = [e for e in events if e[0] == 'pointermove' and abs(e[2] - y) > 11]
        assert moves, events
        held = moves[0][1] - events[0][1]
        assert (held < 100 if mode == 'scroll' else held >= 500), events
    except Exception:
        print('Delayed contact', page.viewport_size, mode, trace.evaluate('t => t.events'), flush=True)
        raise
    finally:
        trace.evaluate('t => t.stop()')
        trace.dispose()
        cdp.detach()
    # Offered to the page in a batch, but the next physical press must
    # still start after this release in the input timestamp sequence.
    return start + (.260 if mode == 'scroll' else .751)


def order(page, net, db):
    at = page.locator
    at('[data-nav=plan]').tap()
    units = at('.plan-unit')
    expect(units).to_have_count(5)
    expect(units.first.locator('[data-grip]')).to_have_count(0)  # completed
    units.first.locator('.order-static').tap()
    expect(at('#toast')).to_have_text('已完成，位置保留')
    assert not net.writes
    original = units.evaluate_all('nodes => nodes.map(n=>n.dataset.unit)')
    moved = [original[0], original[2], original[1], *original[3:]]
    with page.expect_response('**/api/command') as got:
        pull(page,1,2)
    assert got.value.ok
    assert net.writes[-1]['type'] == 'reorderPlan'
    assert net.writes[-1]['baselineCount'] == 3
    assert net.writes[-1]['unitIds'] == moved
    with closing(GatewayBusiness(db).c) as conn:
        saved = conn.execute("SELECT id FROM plan_units WHERE day=? AND status IN ('scheduled','completed') "
                             "ORDER BY position", (net.writes[-1]['day'],)).fetchall()
    assert [s[0] for s in saved] == moved
    at('[data-nav=today]').tap()
    expect(at('.task').nth(1)).to_contain_text('写一段开场白')
    at('[data-nav=plan]').tap()
    with page.expect_response('**/api/command') as got:
        pull(page,1,2,body=True)
    assert got.value.ok and net.writes[-1]['unitIds'] == original
    # Cross a native page transition and grab the numerals before it
    # finishes. Even a cancelled drag must lift and show the landing slots.
    if page.viewport_size['width'] >= 390:
        at('[data-nav=today]').tap()
        expect(at('.landing')).to_be_visible()
        at('[data-nav=plan]').tap()
        expect(units).to_have_count(5)
        pull(page,1,2,cancel=True,immediate=True)
    pull(page,1,2,cancel=True)
    other = at('[data-grip="2"]')
    other.tap()
    expect(other).to_have_attribute('aria-expanded','true')
    page.keyboard.press('Escape')
    expect(other).to_have_attribute('aria-expanded','false')
    pull(page,1,3)  # an optional unit never becomes a baseline via drag
    assert len(net.writes) == 2
    expect(units.nth(1)).to_have_attribute('data-unit', original[1])
    # Do not require a stationary press for a mouse. On the body a
    # finger may drift slightly before lifting, or land just past the edge.
    with page.expect_response('**/api/command') as got:
        direct_pointer(page,units)
    assert got.value.ok and net.writes[-1]['unitIds'] == moved
    expect(units.nth(1)).to_have_attribute('data-unit',moved[1])
    with page.expect_response('**/api/command') as got:
        pull(page,1,2,body=True,jitter=True,overrun=True)
    assert got.value.ok and net.writes[-1]['unitIds'] == original
    expect(units.nth(1)).to_have_attribute('data-unit',original[1])
    if page.viewport_size['width'] == 320:
        finger_scroll(page)
    assert len(net.writes) == 4
    # Delivery time and contact time differ. A scroll and an interrupted
    # drag never write. A real hold, even with slight drift, writes once.
    last = delayed_contact(page, 'scroll')
    last = delayed_contact(page, 'cancel', last)
    assert len(net.writes) == 4
    expect(units.nth(1)).to_have_attribute('data-unit', original[1])
    for mode, wanted in [('hold', moved), ('drift', original)]:
        count = len(net.writes)
        with page.expect_response('**/api/command') as got:
            last = delayed_contact(page, mode, last)
        assert got.value.ok and len(net.writes) == count + 1
        write = net.writes[-1]
        assert write['type'] == 'reorderPlan' and write['unitIds'] == wanted and write['baselineCount'] == 3
        expect(units.nth(1)).to_have_attribute('data-unit', wanted[1])
    # A fresh day has independent slots. The keyboard path writes the same shape.
    at('[data-day="1"]').tap()
    expect(units).to_have_count(2)
    tomorrow = units.evaluate_all('nodes => nodes.map(n=>n.dataset.unit)')
    assert len(tomorrow)==2
    with page.expect_response('**/api/command') as got:
        at('[data-grip="0"]').press('ArrowDown')
    assert got.value.ok and net.writes[-1]['unitIds'] == tomorrow[::-1]
    assert net.writes[-1]['baselineCount'] == 0
    at('[data-day="0"]').tap()
    expect(units.nth(1)).to_have_attribute('data-unit',original[1])
    at('[data-nav=today]').tap()


def river(page, net, db, data):
    at = page.locator
    def check(i):
        button = at('[data-check]').nth(i)
        button.tap()
        expect(button).to_have_attribute('aria-pressed','true')

    check(3)
    check(2)
    expect(at('.landing [data-boat]')).to_have_count(3)
    expect(at('.goal-seal')).to_have_count(0)
    expect(at('.goal-line')).to_have_text('可选行动')
    expect(at('.landing [data-berth]')).to_have_count(1)
    expect(at('.landing .bonus-light')).to_have_count(1)
    check(1)
    expect(at('.goal-seal')).to_have_count(1)
    expect(at('.goal-line')).to_have_text('可选行动')
    expect(at('.landing [data-berth]')).to_have_count(0)
    expect(at('.landing .bonus-light')).to_have_count(1)
    expect(at('.landing [data-boat]')).to_have_count(4)
    at('[data-letter]').tap()
    expect(at('.letter-log [data-instant]')).to_have_count(4)
    expect(at('.letter-log')).to_contain_text('选出老街的 6 张照片')
    at('[data-instant="0"]').tap()
    expect(at('[data-instant="0"]')).to_have_attribute('aria-pressed','true')
    expect(at('.print-plate .lit')).to_have_count(1)
    at('[data-flip="-1"]').tap()
    expect(at('.letter-log [data-instant]')).to_have_count(5)
    picture = at('.print-plate canvas[role=img]')
    expect(at('.goal-imprint')).to_have_attribute('aria-pressed','true')
    expect(picture).to_have_attribute('data-light','07:26')
    expect(at('.print-plate [data-boat]:not(.later)')).to_have_count(1)
    at('[data-instant="4"]').tap()
    expect(picture).to_have_attribute('data-light','21:08')
    sky = 'c=>Array.from(c.getContext("2d").getImageData(100,5,1,1).data)'
    night = picture.evaluate(sky)
    at('[data-instant="0"]').tap()
    expect(picture).to_have_attribute('data-light','07:26')
    assert night != picture.evaluate(sky)
    expect(at('.print-plate [data-boat]:not(.later)')).to_have_count(1)
    skim(page,at('.print-plate'),True)
    expect(picture).to_have_attribute('data-light','21:08')
    expect(at('.print-plate [data-boat]:not(.later)')).to_have_count(5)
    skim(page,at('.print-plate'),False)
    expect(picture).to_have_attribute('data-light','07:26')
    turn = at('.letter-foot')
    bottom = turn.evaluate('node=>node.offsetTop')
    full_height = picture.evaluate('c=>c.clientHeight')
    at('[data-flip="-1"]').tap()
    expect(at('.letter-facts')).to_have_text('暂无行动记录')
    expect(at('.print-plate [data-boat]')).to_have_count(0)
    assert turn.evaluate('node=>node.offsetTop') == bottom
    assert picture.evaluate('c=>c.clientHeight') > full_height
    at('#close').tap()
    check(4)
    before = at('.landing [data-boat]').evaluate_all('ns=>ns.map(n=>n.dataset.boat)')
    assert len(before)==len(set(before))==5
    # Adding a new optional action on another client leaves the achievement intact.
    b = GatewayBusiness(db)
    with closing(b.c):
        b.command('schedule',{'day':b.today(), 'actionIds':[data['pending']], 'baseline':False},
                  'another-client',b.rev())
    page.reload()
    expect(at('.goal-seal')).to_have_count(1)
    expect(at('.landing [data-boat]')).to_have_count(5)
    expect(at('.task')).to_have_count(6)
    at('[data-nav=growth]').tap()
    today = at('[data-grow-day="6"]')
    expect(today.locator('[data-boat]')).to_have_count(5)
    after = today.locator('[data-boat]').evaluate_all('ns=>ns.map(n=>n.dataset.boat)')
    assert after == before, (before,after)
    skim(page,at('.river-dates'),True)
    expect(at('[data-reach="0"]:enabled').first).to_be_visible()
    at('[data-grow-day="5"]').tap()
    expect(picture).to_have_attribute('data-light','06:53')
    expect(at('.letter-log')).to_contain_text('到早市买一小束花')
    at('[data-flip="1"]').tap()
    expect(at('.letter-facts')).to_have_text('暂无行动记录')
    at('[data-flip="1"]').tap()
    expect(at('.letter-log')).to_contain_text('读完《河的另一边》第一章')
    at('#close').tap()
    skim(page,at('.river-dates'),False)
    expect(at('[data-reach="-7"]:enabled').first).to_be_visible()
    today.tap()
    expect(today).to_have_attribute('aria-pressed','true')
    expect(at('.letter-facts')).to_contain_text('完成 5 个行动单元')
    at('#close').tap()
    expect(at('#daydetail')).to_be_hidden()
    # The engraved day opens the same day and genuine completion records.
    at('.collection-item').last.tap()
    piece = at('.open-piece')
    medal = piece.locator('.turn-medal')
    medal.tap()
    expect(medal).to_have_attribute('aria-pressed','true')
    award_date = piece.locator('time').get_attribute('datetime')
    piece.locator('[data-award-day]').tap()
    expect(at('.letter-front')).to_have_attribute('data-date',award_date)
    expect(at('.print-plate [data-boat]').first).to_be_visible()
    at('#close').tap()
    at('[data-grow-day="5"]').tap()
    expect(at('.letter-facts')).to_contain_text('完成 5 个行动单元')
    aligned(page)
    at('#askDay').tap()
    expect(at('#modeName')).to_have_text('复盘 · 只读')
    assert not net.messages


def exchange(page, net, db, data):
    at = page.locator
    draft = at('#input').input_value()
    at('#closeChat').tap()
    at('[data-nav=plan]').tap()
    at('[data-view=matrix]').tap()
    at('#fab').press('Shift+Enter')
    at(f'.matrix-action[data-ref="{data["edit"]}"]').tap()
    at('.matrix-action').filter(has_text='配上简短').tap()
    at('#fab').tap()
    expect(at('#input')).to_have_value('')
    expect(at('#refs .chip')).to_have_count(2)
    expect(at('#modeName')).to_have_text('普通对话')
    request = '把给照片配字挪到后天。'
    at('#input').fill(request)
    at('#swapDraft').tap()
    expect(at('#input')).to_have_value(draft)
    expect(at('#refs .chip')).to_have_count(1)
    at('#swapDraft').tap()
    expect(at('#input')).to_have_value(request)
    with page.expect_response('**/api/chat-submit') as got:
        at('#send').tap()
    assert got.value.ok
    assert 'entry' not in net.messages[-1]['context']
    at('#swapDraft').tap()
    review = '我想回看这一天。'
    at('#input').fill(review)
    with page.expect_response('**/api/chat-submit') as got:
        at('#send').tap()
    assert got.value.ok
    records = rows(db, """SELECT r.text,c.context_json,c.refs_json FROM chat_context c
                         JOIN raw_inputs r ON c.input_id=r.id WHERE r.text IN (?,?) ORDER BY r.rowid""",
                   (request,review))
    assert len(records)==2
    ctx, refs = json.loads(records[0][1]), json.loads(records[0][2])
    assert ctx['page']=='plan' and ctx['view']=='matrix' and 'entry' not in ctx
    assert [r['type'] for r in refs]==['action','action']
    ctx, refs = json.loads(records[1][1]), json.loads(records[1][2])
    assert ctx['page']=='growth' and ctx['entry']['type']=='review'
    assert refs[0]['type']=='day' and refs[0]['date']==ctx['entry']['suggestedRange']['startDate']
    at('#closeChat').tap()
    at('[data-nav=growth]').tap()
    expect(at('.review-choices')).to_be_visible()
    at('[data-review-last]').tap()
    at('.head-quote').tap()
    at('[data-nav=today]').tap()
    at('.task').first.tap()
    at('#fab').tap()
    expect(at('#modeName')).to_have_text('复盘 · 只读')
    at('#endEntry').tap()
    expect(at('#draftMode')).to_be_hidden()
    aligned(page)


def independent_drafts(page, net):
    at = page.locator
    # Even with two separate reflection drafts, a new reference from the page
    # still starts in ordinary chat. The active mode is never guessed from text.
    def quote():
        at('#closeChat').tap()
        at('[data-nav=today]').tap()
        at('#fab').press('Shift+Enter')
        at('.task').first.tap()
        at('#fab').tap()
        expect(at('#modeName')).to_have_text('普通对话')
        expect(at('#input')).to_have_value('')
        expect(at('#refs .chip')).to_have_count(1)

    for kind, message in [('task','第一次记录'), ('state','第二次记录')]:
        at('#input').fill(message)
        at('#closeChat').tap()
        at('[data-nav=growth]').tap()
        expect(at('.review-choices')).to_be_visible()
        at(f'[data-review-kind="{kind}"]').tap()
        at('#appendPrompt').tap()
        expect(at('#modeName')).to_have_text('复盘 · 只读')
        quote()
    for text in ('第二次记录','第一次记录'):
        at('#swapDraft').tap()
        expect(at('#modeName')).to_have_text('复盘 · 只读')
        assert at('#input').input_value().startswith(text)
    assert len(net.messages) == 2


def main():
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=os.getenv('CHROMIUM') or None)
        for width,height in ((390,844),(320,640)):
            with tempfile.TemporaryDirectory() as tmp:
                db = Path(tmp) / 'river.sqlite'
                data = build_week(db)
                with session(browser,db,width,height) as (page,net):
                    expect(page.locator('.task')).to_have_count(5)
                    if width == 320:
                        short_screen(page,net)
                    order(page,net,db)
                    river(page,net,db,data)
                    exchange(page,net,db,data)
                    independent_drafts(page,net)
                first = Path(tmp) / 'empty.sqlite'
                build_fixture(first,'empty')
                with session(browser,first,width,height) as (page,net):
                    first_visit(page,net)
                    unmarked_day(page,net,first)
        browser.close()
    print('PASS 390 and 320 / pointer drag, queued hold, touch drift, landing, cancel, scroll, baseline, keyboard and Today')
    print('PASS goal and optional credits, receipt dates, post-add stability, same boats on reload, missing day')
    print('PASS marked minute changes the print, stable page controls, earned medal opens the recorded day')
    print('PASS swipe along the week and scrub the day forward and backward without claiming future completions')
    print('PASS cross-page quote isolates review, both drafts survive, explicit picker and SQLite contexts')
    print('PASS multiple independent drafts, first visit, setup from queued message and back without resending')
    print('PASS 320x568 expanded editing controls are reachable above navigation without implicit scrolling')
    print('PASS grouped manual actions yield one reversible print and no invented goal on an unmarked day')


if __name__ == '__main__':
    main()
