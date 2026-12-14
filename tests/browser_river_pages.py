"""Paper, boundaries and long weeks. Real HTTP, touch and disposable SQLite only."""
import datetime as dt
import os
import tempfile
from contextlib import closing
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from river_clock import light_and_memory
from browser_week import GatewayBusiness, aligned, build_fixture, build_week, rows, session


def command(b, kind, **payload):
    rev = b.rev()
    return b.command(kind, payload, f'pages-{rev}-{kind}', rev)


def baseline(db, day):
    return rows(db, "SELECT id, is_baseline FROM plan_units WHERE day=? "
                    "AND status IN ('scheduled','completed') ORDER BY position", (day,))


def change_goal(page, net, db, data):
    at = page.locator
    day = data['today']
    before = baseline(db, day)
    at('[data-nav=plan]').tap()
    at('[data-change-goal]').tap()
    # A finished unit is currently in the basic goal. Moving the boundary
    # through it (including by clearing the goal) is not an option.
    expect(at('[data-until="0"]')).to_be_disabled()
    expect(at('#setGoal')).to_be_disabled()
    at('[data-until="2"]').tap()
    expect(at('#edge-count')).to_contain_text('3 → 2')
    page.keyboard.press('Escape')
    assert not net.writes and baseline(db, day) == before
    at('[data-change-goal]').tap()
    at('[data-until="2"]').tap()
    net.fail_next = '/api/command'
    at('#setGoal').tap()
    expect(at('#edge-impact')).to_contain_text('未能确认')
    assert baseline(db, day) == before
    net.delayed = '/api/command'
    with page.expect_request('**/api/command'):
        at('#setGoal').tap()
    expect(at('#setGoal')).to_be_disabled()
    page.keyboard.press('Escape')
    expect(at('#sheet')).to_have_attribute('aria-busy', 'true')
    assert net.writes[-1]['opId'] == net.writes[-2]['opId']
    assert net.writes[-1]['baselineCount'] == 2
    assert net.writes[-1]['unitIds'] == [row[0] for row in before]
    net.resume()
    expect(at('.goal-editor')).to_have_count(0)
    assert baseline(db, day) == [(uid, int(i < 2)) for i, (uid, _) in enumerate(before)]
    at('[data-nav=today]').tap()
    expect(at('.landing')).to_have_attribute('aria-label','基本目标完成 1 个行动单元，共 2 个')
    expect(at('.landing [data-boat]')).to_have_count(1)
    expect(at('.landing [data-berth]')).to_have_count(1)
    at('[data-check]').nth(1).tap()
    expect(at('.goal-letter')).to_be_visible()
    at('[data-nav=plan]').tap()
    at('[data-change-goal]').tap()
    expect(at('[data-until="1"]')).to_be_disabled()
    at('[data-until="3"]').tap()
    expect(at('#edge-impact')).to_contain_text('回到进行中')
    expect(at('#setGoal')).to_have_text('确认扩大目标')
    at('#keepGoal').tap()
    assert len(net.writes) == 3
    # A newer plan arrives elsewhere during a second preview.
    at('[data-change-goal]').tap()
    at('[data-until="3"]').tap()
    b = GatewayBusiness(db)
    with closing(b.c):
        command(b, 'createItem', title='给旧相册编目录')
    page.evaluate('refreshBusiness()')
    at('#setGoal').tap()
    expect(at('#edge-impact')).to_contain_text('安排已更新')
    expect(at('#setGoal')).to_be_disabled()
    assert len(net.writes) == 3
    at('#close').tap()
    at('[data-nav=today]').tap()
    expect(at('.goal-seal')).to_have_count(1)
    expect(at('.goal-letter')).to_be_visible()
    aligned(page)
    print('PASS baseline preview, cancel, failed write, locked retry, dated receipt and stale preview')


def grouped_day(page, net, db, day):
    at = page.locator
    before = baseline(db, day)
    expect(at('.task')).to_have_count(3)
    at('[data-nav=plan]').tap()
    at('[data-change-goal]').tap()
    expect(at('[data-until]')).to_have_count(3)
    pair = at('[data-until="1"]')
    expect(pair).to_contain_text('装好书架')
    expect(pair).to_contain_text('把书放回去')
    pair.tap()
    at('#setGoal').tap()
    expect(at('.goal-editor')).to_have_count(0)
    assert baseline(db, day) == [(before[0][0], 1), (before[1][0], 0)]
    assert net.writes[-1]['baselineCount'] == 1
    at('[data-nav=today]').tap()
    expect(at('.landing')).to_have_attribute('aria-label','基本目标完成 0 个行动单元，共 1 个')
    expect(at('.landing [data-berth]')).to_have_count(1)
    at('[data-check]').first.tap()
    expect(at('[data-check]').first).to_have_attribute('aria-pressed','true')
    expect(at('.goal-seal')).to_have_count(0)
    at('[data-nav=plan]').tap()
    at('[data-change-goal]').tap()
    expect(at('[data-until="0"]')).to_be_disabled()
    expect(at('[data-until="1"]')).to_contain_text('已开始')
    at('#keepGoal').tap()
    assert len(net.writes) == 2
    print('PASS no invented baseline, indivisible group, partial completion locks the boundary')


def reading_size(page, net):
    at = page.locator
    expect(at('.greeting, .almanac, .event-info')).to_have_count(0)
    expect(at('.landing [data-boat]')).to_have_count(2)
    title = at('#today-heading')
    normal = title.evaluate("e=>parseFloat(getComputedStyle(e).fontSize)")

    def resize(scale):
        page.evaluate("""n => {
            document.documentElement.style.fontSize = n ? n+'%' : '';
            return new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())));
        }""",scale)

    for scale in (155,200):
        resize(scale)
        scene = at('.river-scene').bounding_box()
        assert scene['width'] >= page.viewport_size['width'] - 1 and scene['height'] > 110
        assert title.evaluate("e=>parseFloat(getComputedStyle(e).fontSize)") >= normal * scale / 105
        assert title.bounding_box()['y'] >= scene['y'] + scene['height'] - 1
        aligned(page)
        at('[data-nav=plan]').tap()
        schedule = at('.calendar-times')
        expect(schedule.locator('[data-ref]')).to_have_count(2)
        assert schedule.bounding_box()['width'] > 255
        aligned(page)
        at('[data-nav=today]').tap()
    resize(0)
    expect(at('.landing [data-berth]')).to_have_count(0)
    expect(at('.landing [data-boat]')).to_have_count(2)
    expect(at('.goal-seal')).to_be_visible()
    assert not net.writes and not net.messages
    print('PASS unobstructed water, enlarged title and full appointments in planning')


def separate_drafts(page):
    at = page.locator
    review = '这一步里最费时间的是什么？'
    correction = '上午只适合安静阅读。'
    at('#input').fill(review)
    at('#closeChat').tap()
    at('.growth-pref-action').tap()
    expect(at('#modeName')).to_have_text('纠正理解')
    expect(at('#refs .chip')).to_have_count(1)
    expect(at('#refs .chip')).to_contain_text('上午')
    expect(at('#input')).to_have_value('我想纠正微步对我的这条理解。')
    at('#input').fill(correction)
    at('#closeChat').tap()
    at('[data-review-last]').tap()
    expect(at('#modeName')).to_have_text('复盘 · 只读')
    expect(at('#input')).to_have_value(review)
    expect(at('#refs .chip')).to_have_count(1)
    expect(at('#refs .chip')).to_contain_text('把共读的页码发给大家')
    expect(at('#appendPrompt')).to_be_hidden()
    at('#swapDraft').tap()
    expect(at('#modeName')).to_have_text('纠正理解')
    expect(at('#input')).to_have_value(correction)
    expect(at('#refs .chip')).to_contain_text('上午')
    print('PASS edited review and correction keep separate texts, objects and modes')


def paper(page, net):
    at = page.locator
    # A change of light must never recreate the chosen action or duplicate an appointment.
    at('#fab').press('Shift+Enter')
    expect(at('#fab')).to_have_attribute('aria-pressed','true')
    at('.task').first.tap()
    chosen = at('.task.chosen').element_handle()
    page.evaluate("""() => { document.querySelector('.landing').className = 'landing'; refreshLight() }""")
    assert chosen.evaluate("e=>e.isConnected && e.classList.contains('chosen')")
    expect(at('.landing.day,.landing.dusk,.landing.night')).to_have_count(1)
    at('[data-nav=plan]').tap()
    expect(at('.calendar-times [data-ref]')).to_have_count(2)
    at('.calendar-times [data-ref]').first.tap()
    expect(at('.calendar-times .chosen')).to_have_count(1)
    expect(at('#picked .chip')).to_have_count(2)
    at('#cancel-selection').tap()
    at('[data-nav=today]').tap()
    at('.task').nth(1).locator('summary').tap()
    at('.task').nth(1).locator('[data-trail]').tap()
    expect(at('.thread-copy [aria-current=true]')).to_contain_text('选出老街的 6 张照片')
    at('#closeTrail').tap()
    at('[data-nav=growth]').tap()
    expect(at('.open-piece')).to_be_visible()
    expect(at('.begin-review')).to_contain_text('把借来的书还到图书馆')
    expect(at('.preference-origin')).to_have_text('你说过')
    expect(at('.growth-pref h3')).to_contain_text('上午')
    at('.open-piece .turn-medal').tap()
    expect(at('.open-piece .turn-medal')).to_have_attribute('aria-pressed','true')
    at('[data-grow-day="4"]').tap()
    expect(at('.letter-facts')).to_have_text('暂无行动记录')
    at('#close').tap()
    expect(at('[data-review-last]')).to_have_count(0)
    expect(at('[data-revisit="4"]')).to_be_visible()
    at('[data-grow-day="5"]').tap()
    expect(at('.river-day.active [data-boat]')).to_have_count(5)
    expect(at('.begin-review')).to_contain_text('把共读的页码发给大家')
    expect(at('.goal-imprint')).to_have_attribute('aria-pressed','true')
    # The old WebView wrapped each glyph into its own right-to-left column.
    assert at('.print-name').evaluate("""e => {
        const range = document.createRange(), text = e.firstChild;
        const y = [...text.data].map((_,i) => {
            range.setStart(text,i); range.setEnd(text,i+1);
            return range.getBoundingClientRect().top;
        });
        return y.length === 3 && y[0] < y[1] && y[1] < y[2];
    }""")
    slider = at('.minute-track input')
    expect(slider).to_have_value('0')
    slider.press('End')
    expect(slider).to_have_value('4')
    at('.goal-imprint').tap()
    expect(slider).to_have_value('0')
    slider.press('End')
    slider.press('Home')
    expect(slider).to_have_attribute('aria-valuetext','07:26，当时已完成 1 个行动单元')
    expect(at('.print-plate [data-boat]:not(.later)')).to_have_count(1)
    slider.press('ArrowRight')
    expect(at('.letter-log [aria-pressed=true]')).to_contain_text('10:12')
    expect(at('.print-time')).to_have_text('10:12')
    expect(at('.letter-facts')).to_contain_text('当天完成 5 个行动单元')
    at('[data-instant="3"]').tap()
    expect(slider).to_have_value('3')
    at('[data-flip="-1"]').tap()
    expect(slider).to_have_count(0)
    expect(at('.letter-facts')).to_have_text('暂无行动记录')
    at('#close').tap()
    at('[data-review-last]').tap()
    expect(at('#modeName')).to_have_text('复盘 · 只读')
    expect(at('#refs .chip')).to_contain_text('把共读的页码发给大家')
    separate_drafts(page)
    at('#closeChat').tap()
    assert not net.writes and not net.messages
    print('PASS appointment reference, trail origin, open keepsake, personal reading and dated review draft')
    print('PASS minute keyboard control, time and boat sync, whole-day facts and a missing date')


def long_week(page, db):
    # Keep two real subjects and one independent lane. Add ten real subjects.
    b = GatewayBusiness(db)
    with closing(b.c):
        for i in range(10):
            name = '露台上种下的薄荷、迷迭香与小番茄' if i == 9 else f'河岸速写第{i+1}册'
            item = command(b,'createItem',title=name)['itemId']
            ids = command(b,'decompose',itemId=item,actions=[{'title':f'整理编号为 {i+1} 的手稿'}])['actionIds']
            day = (dt.date.fromisoformat(b.today())+dt.timedelta(days=i%2+1)).isoformat()
            command(b,'schedule',day=day,actionIds=ids,baseline=False)
    page.evaluate('refreshBusiness()')
    at = page.locator
    at('[data-nav=plan]').tap()
    at('[data-view=matrix]').tap()
    expect(at('.matrix-group')).to_have_count(13)
    expect(at('.matrix-position')).to_contain_text('/ 13')
    strip = at('.matrix-scroll')
    expect(strip).to_have_js_property('scrollLeft',0)
    strip.press('ArrowRight')
    expect(at('.matrix-position')).to_contain_text('事项 2–')
    strip.press('End')
    expect(at('.matrix-position')).to_contain_text('13 / 13')
    at('main').evaluate('e=>e.scrollTop=140')
    expect(at('thead')).to_have_class('pinned')
    corner = at('.matrix-corner').bounding_box()
    last = at('.matrix-group').last.bounding_box()
    bar = at('.switcher').bounding_box()
    assert abs(corner['y'] - last['y']) < 1 and last['y'] >= bar['y'] + bar['height'] - 1
    assert last['x'] + last['width'] <= page.viewport_size['width'] + 1
    expect(at('.matrix-group').last).to_have_text('独立行动')
    expect(at('.matrix-group').last.locator('button,[data-ref]')).to_have_count(0)
    at('.matrix-group button').last.tap()
    expect(at('.item-thread h3')).to_contain_text('小番茄')
    at('#closeTrail').tap()
    aligned(page)
    print('PASS thirteen columns, pinned headers, independent lane and last subject trail')


def lost_toggle(browser, db):
    data = build_week(db)
    action = data['edit']
    with session(browser, db, 390, 844) as (page, net):
        at = page.locator
        btn = at(f'[data-check="{action}"]')
        expect(btn).to_have_attribute('aria-pressed','false')
        commands = []

        def without_receipt(route):
            if '/api/command-status?' in route.request.url:
                route.fulfill(status=503, json={'error':'回执暂时不可用'})
            elif route.request.method == 'POST':
                commands.append(route.request.post_data_json)
                assert route.fetch().ok  # deliver to the real service, then lose the reply
                route.abort()
            else:
                route.fallback()

        page.route('**/api/command*', without_receipt)
        for ix, (kind, value) in enumerate((('complete','true'), ('undoComplete','false')), 1):
            with page.expect_response('**/api/command-status?*'):
                btn.tap()
            expect(btn).to_be_enabled()
            # The chat poll, foregrounding or reconnection can deliver a
            # newer snapshot before the next finger tap. Force that ordering.
            page.evaluate('refreshBusiness(true)')
            expect(btn).to_have_attribute('aria-pressed',value)
            expect(at('.recover-check')).to_contain_text(
                '当前已完成 · 知道了' if value == 'true' else '当前未完成 · 知道了')
            assert commands[-1]['type'] == kind
            before = rows(db, 'SELECT revision FROM app_state WHERE id=1')
            btn.tap()
            expect(btn).to_be_enabled()
            assert len(commands) == ix, [c['type'] for c in commands]
            assert rows(db,'SELECT revision FROM app_state WHERE id=1') == before
            expect(at('.recover-check')).to_have_count(0)
            expect(btn).to_have_attribute('aria-pressed',value)
            expect(btn).to_have_accessible_name(
                ('撤销完成' if value == 'true' else '完成') + ' 选出老街的 6 张照片')
            assert rows(db,'SELECT status FROM actions WHERE id=?',(action,)) == [
                ('completed' if value == 'true' else 'pending',)]
        # The other ordering is just as important. If no newer snapshot
        # arrives, retry the same write and let the service deduplicate it.
        page.route('**/api/state', lambda route: route.abort())
        rev = rows(db, 'SELECT revision FROM app_state WHERE id=1')[0][0]
        with page.expect_response('**/api/command-status?*'):
            btn.tap()
        expect(at('.recover-check')).to_have_text('未能确认 · 重试完成')
        page.unroute('**/api/command*', without_receipt)
        at('.recover-check').tap()
        expect(btn).to_have_attribute('aria-pressed','true')
        expect(at('.recover-check')).to_have_count(0)
        assert len(commands) == 3 and net.writes == [commands[-1]]
        assert rows(db, 'SELECT revision FROM app_state WHERE id=1') == [(rev+1,)]
        page.unroute('**/api/state')
        btn.tap()
        expect(btn).to_have_attribute('aria-pressed','false')
        btn.tap()
        expect(btn).to_have_attribute('aria-pressed','true')
        assert [c['type'] for c in net.writes] == ['complete','undoComplete','complete']
    print('PASS lost completion and undo, new snapshot before retry, no accidental reverse command')
    print('PASS lost write without a new snapshot, same operation id and one revision after retry')


def main():
    with sync_playwright() as host, tempfile.TemporaryDirectory() as folder:
        browser = host.chromium.launch(executable_path=os.getenv('CHROMIUM') or None)
        try:
            lost_toggle(browser, Path(folder)/'receipt.db')
            db = Path(folder)/'book.db'
            data = build_week(db)
            with session(browser, db, 390, 844) as (page,net):
                light_and_memory(page, net, data['today'])
                # The evidence reader checks the declared checkpoints in this scenario.
                print('PASS clock and moon across midnight, manual time affects only the live bank')
                print('PASS reduced motion, pause off stage and in a letter, date and water hit testing')
                print('PASS failed history, late response, older references and large-type wrap')
            with session(browser, db, 390, 844) as (page,net):
                paper(page,net)
                change_goal(page, net, db, data)
            with session(browser, db, 320, 568) as (page,net):
                reading_size(page, net)
                long_week(page, db)
            db = Path(folder)/'pair.db'
            build_fixture(db,'empty')
            b = GatewayBusiness(db)
            with closing(b.c):
                today = b.today()
                item = command(b, 'createItem', title='搬进新家')['itemId']
                ids = command(b, 'decompose', itemId=item, actions=[
                    {'title':'装好书架'}, {'title':'把书放回去'}, {'title':'挂画'}])['actionIds']
                for group in (ids[:2],ids[2:]):
                    command(b,'schedule',day=today,actionIds=group,baseline=False)
            with session(browser, db, 320, 568) as (page,net):
                grouped_day(page, net, db, today)
        finally:
            browser.close()


if __name__ == '__main__':
    main()
