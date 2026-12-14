"""Real local chat, approval and SQLite. Only provider responses are scripted."""
import datetime as dt
import json
import os
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from browser_week import GatewayBusiness, build_week, rows, session

OLD = '按时间顺序选片。'
PROPOSED = '选片时先看看当天的光线，再看构图。'


def conversation(browser, db, width, height):
    build_week(db)
    service = GatewayBusiness(db)
    with closing(service.c):
        key = service.command('setMethod', {'scope':'影集', 'key':'选片', 'content':OLD},
                              'original', service.rev())['knowledgeId']

    def method():
        return rows(db, 'SELECT content, version FROM personal_knowledge WHERE id=?', (key,))

    release = threading.Event()
    calls = []
    create = {'type':'createItem', 'payload':{'title':'沿河的声音'}}
    update = {'type':'setMethod', 'payload':{'scope':'影集', 'key':'选片', 'content':PROPOSED}}
    responses = [
        ([create], '我记下了。'),
        ([update], '选片时先看光线。'),
        ([update], '以后先看光线。'),
        ([], '我记下了。'),  # The same words can be returned without a write.
    ]

    def model(messages, tools):
        index = len(calls)
        calls.append(index)
        if not index:
            assert release.wait(20)
        commands, text = responses[index]
        args = {'commands':commands, 'reason':'固定回复，检查消息和写入是否一致', 'reply':text}
        return {'content':None, 'tool_calls':[{'id':'tc', 'type':'function', 'function':{
            'name':'apply_changes', 'arguments':json.dumps(args)}}]}

    with session(browser, db, width, height, model=model) as (page, net):
        at = page.locator

        def send(text):
            at('#input').fill(text)
            with page.expect_response('**/api/chat-submit') as response:
                at('#send').tap()
            assert response.value.ok

        expect(at('.task')).to_have_count(5)
        at('#fab').tap()
        receipts = at('.business-receipt')
        try:
            send('下次去老街，想试试录下沿河的声音。先记下来。')
            expect(at('.queue-wave')).to_be_visible(timeout=12000)
            at('.queue-wave').tap()
            expect(receipts).to_have_count(0)
            assert len(net.messages) == 1
        finally:
            release.set()
        expect(receipts).to_have_text('已写入 · 事项', timeout=12000)
        assert len(rows(db, 'SELECT id FROM items WHERE title=?', ('沿河的声音',))) == 1

        send('以后选片先看光线，再看构图。帮我记下来。')
        panel = at('#approvalList')
        heading = panel.get_by_text('待你确认 · 尚未写入', exact=True)
        # No scroll or implicit locator action before checking the first
        # readable line. Short viewports must not start on the accept button.
        expect(heading).to_be_in_viewport(ratio=1, timeout=12000)
        expect(panel.locator('.approval-title')).to_have_text('影集 · 选片')
        expect(panel.locator('.approval-wording dd')).to_have_text([OLD, PROPOSED])
        expect(panel.get_by_text('确认全部', exact=True)).to_be_in_viewport(ratio=1)
        expect(receipts).to_have_count(1)
        assert method() == [(OLD, 1)]
        panel.get_by_text('不修改', exact=True).tap()
        expect(panel).to_be_hidden()
        assert method() == [(OLD, 1)]
        expect(receipts).to_have_count(1)

        send('我再想了想，还是先看光线吧。')
        expect(heading).to_be_in_viewport(ratio=1, timeout=12000)
        expect(at('#toast.on[data-origin=approval]')).to_have_count(0)
        assert method() == [(OLD, 1)]
        panel.get_by_text('确认全部', exact=True).tap()
        expect(receipts).to_have_text(['已写入 · 事项', '已写入 · 个人认知'], timeout=12000)
        assert method() == [(PROPOSED, 2)]

        send('再说说你的看法。')
        expect(at('.msg.assistant')).to_have_count(4, timeout=12000)
        expect(at('.msg.assistant').last).to_contain_text('我记下了。')
        expect(receipts).to_have_count(2)
        assert method() == [(PROPOSED, 2)]
        assert len(net.messages) == len(calls) == 4


def crossed_responses(browser, db):
    """The proposal endpoint can observe the next state before history."""
    build_week(db)
    written, processing, release = threading.Event(), threading.Event(), threading.Event()

    def model(messages, tools):
        if not written.is_set():
            assert written.wait(25)
            changes = [{'type':'setKnowledge','payload':{'content':'喜欢在散步时观察天光'}}]
        else:
            processing.set()
            assert release.wait(25)
            changes = []
        args = {'commands':changes, 'reason':'按请求记录', 'reply':'先看看这片天。'}
        return {'content':None, 'tool_calls':[{'id':'tc', 'type':'function', 'function':{
            'name':'apply_changes', 'arguments':json.dumps(args)}}]}

    with session(browser, db, 390, 844, model=model) as (page, net):
        at = page.locator
        expect(at('.task')).to_have_count(5)
        at('#fab').tap()

        def submit(text):
            at('#input').fill(text)
            with page.expect_response('**/api/chat-submit') as sent:
                at('#send').tap()
            assert sent.value.ok

        try:
            submit('帮我记住，我喜欢在散步时看看天光。')
            expect(at('.queue-wave')).to_have_count(1, timeout=10000)
            submit('顺便聊聊昨天的晚霞。')
            expect(at('.queue-status')).to_have_count(2)
            # Hold the next history read. The existing active job should
            # become an approval while the independent reply remains queued.
            net.delayed = '/api/chat-history'
            # A poll can emit 'request' just before the route is paused.
            # The next poll depends on this response, so wait for the
            # actual intercepted request instead of a later network event.
            deadline = time.monotonic() + 8
            while net.on_hold is None and time.monotonic() < deadline:
                page.wait_for_timeout(10)
            assert net.on_hold and net.on_hold.request.url == net.origin + '/api/chat-history'
            assert net.on_hold.request.method == 'GET'
            written.set()
            assert processing.wait(8)
            page.evaluate('window.weibuQueueApprovals()')
            expect(at('.approval-card')).to_be_visible()
            assert net.on_hold
            expect(at('.queue-status')).to_have_count(1)
            expect(at('.queue-wave')).to_have_count(0)
            expect(at('.business-receipt')).to_have_count(0)
            net.resume()
            expect(at('.queue-wave')).to_have_count(1)
            expect(at('.queue-status')).to_have_count(1)
            expect(at('.approval-card')).to_be_visible()
        finally:
            written.set()
            release.set()
            if net.on_hold:
                net.resume()
        expect(at('.queue-status')).to_have_count(0, timeout=10000)
        at('#approvalList').get_by_text('不修改',exact=True).tap()
        expect(at('#approvalList')).to_be_hidden()
        assert len(net.messages) == 2


def move_decision(browser, db):
    data = build_week(db)
    business = GatewayBusiness(db)
    day = data['today']
    tomorrow = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
    with closing(business.c):
        business.set_permissions(dict(business.permissions(), planning='confirm'), business.rev())

    def assignment():
        return rows(db, """SELECT u.id,u.day,u.is_baseline,a.estimated_minutes
                       FROM plan_units u JOIN plan_unit_actions m ON u.id=m.unit_id
                       JOIN actions a ON m.action_id=a.id
                       WHERE a.id=? AND m.active=1 AND u.status='scheduled'""", (data['edit'],))

    before = assignment()
    assert len(before) == 1 and before[0][1:] == (day, 1, 25)
    changes = [
        {'type':'editAction', 'payload':{'actionId':data['edit'], 'minutes':40}},
        # An omitted baseline means optional in the new day, even for a basic unit.
        {'type':'moveUnit', 'payload':{'unitId':before[0][0], 'day':tomorrow}},
    ]

    def model(messages, tools):
        args = {'commands':changes, 'reason':'今天临时有事。', 'reply':'移到明天了。'}
        return {'content':None, 'tool_calls':[{'id':'tc', 'type':'function', 'function':{
            'name':'apply_changes', 'arguments':json.dumps(args)}}]}

    with session(browser, db, 390, 844, model=model) as (page, net):
        at = page.locator
        expect(at('.task')).to_have_count(5)
        at('#fab').tap()
        at('#input').fill('选照片移到明天，有空再做吧，估计要 40 分钟。')
        at('#send').tap()
        card = at('.approval-card')
        expect(card.locator('.proposal-pair small')).to_have_text(['预计','日期','归属'], timeout=12000)
        expect(card.locator('.approval-title')).to_have_text(['选出老街的 6 张照片'] * 2)
        expect(card.locator('.proposal-pair span:first-of-type')).to_have_text(
            ['25 分钟', day, '基本目标'])
        expect(card.locator('.proposal-pair strong')).to_have_text(
            ['40 分钟', tomorrow, '可选行动'])
        expect(card.locator('.approval-row details')).to_have_count(2)
        assert assignment() == before
        held = []

        def postpone(route):
            if route.request.method == 'POST':
                held.append(route)
            else:
                route.fallback()

        page.route('**/api/approvals', postpone)
        confirm = card.get_by_text('确认全部', exact=True)
        confirm.tap()
        expect(card).to_have_attribute('aria-busy', 'true')
        expect(card.locator('button:disabled')).to_have_count(2)
        expect(card.get_by_role('status')).to_contain_text('正在提交')
        expect(at('.business-receipt')).to_have_count(0)
        assert assignment() == before
        assert len(held) == 1
        held[0].fulfill(status=503, json={'error':'暂时无法提交'})
        expect(card.get_by_role('status')).to_contain_text('尚未确认')
        expect(confirm).to_be_enabled()
        assert assignment() == before
        page.unroute('**/api/approvals', postpone)
        confirm.tap()
        expect(card).to_have_count(0)
        expect(at('.business-receipt')).to_contain_text('规划', timeout=12000)
        after = assignment()
        assert len(after) == 1 and after[0][1:] == (tomorrow, 0, 40)
        assert len(net.messages) == 1
        assert rows(db, 'SELECT status FROM chat_approvals') == [('applied',)]
    print('PASS recorded minutes, day and goal membership, busy and failed approval, single applied retry')


def new_action_decision(browser, db):
    data = build_week(db)
    b = GatewayBusiness(db)
    with closing(b.c):
        b.set_permissions(dict(b.permissions(), intake='confirm', planning='auto'), b.rev())
    title = '顺路归还雨伞'
    def model(messages, tools):
        args = {'commands':[
            {'type':'createSingleAction', 'as':'new-errand', 'payload':{'title':title,'minutes':5}},
            {'type':'schedule', 'payload':{'day':data['today'],'actionIds':['new-errand']}},
        ], 'reason':'今天回家时顺路做。', 'reply':'已经排好了。'}
        return {'content':None, 'tool_calls':[{'id':'tc', 'type':'function', 'function':{
            'name':'apply_changes', 'arguments':json.dumps(args)}}]}

    with session(browser, db, 320, 568, model=model) as (page,net):
        at = page.locator
        at('#fab').tap()
        at('#input').fill('今天再加一件小事，顺路归还雨伞，五分钟。')
        at('#send').tap()
        card = at('.approval-card')
        expect(card.locator('.approval-kind')).to_have_text(['新增独立行动','安排行动'], timeout=12000)
        expect(card.locator('.approval-action')).to_contain_text(title)
        expect(card.locator('.approval-facts').last).to_contain_text('可选行动')
        expect(card).not_to_contain_text('待解析引用')
        expect(card.locator('[data-field],[data-edit]')).to_have_count(0)
        assert not rows(db,'SELECT id FROM actions WHERE title=?',(title,))
        card.get_by_text('确认全部',exact=True).tap()
        expect(card).to_have_count(0)
        expect(at('.business-receipt')).to_be_visible(timeout=12000)
        at('#closeChat').tap()
        only = at('.task').filter(has_text=title)
        expect(only).to_have_count(1)
        only.locator('summary').tap()
        expect(only.locator('.action-parent,[data-trail]')).to_have_count(0)
        expect(at('.landing [data-berth]')).to_have_count(2)
        assert len(rows(db,'SELECT id FROM actions WHERE title=?',(title,))) == len(net.messages) == 1
    print('PASS creation and schedule share one proposal title, no fake saved parent and no extra basic boat')


if __name__ == '__main__':
    with sync_playwright() as play, tempfile.TemporaryDirectory() as tmp:
        browser = play.chromium.launch(executable_path=os.getenv('CHROMIUM') or None)
        for w,h in [(390,844), (320,568)]:
            conversation(browser, Path(tmp) / f'chat-{w}.sqlite', w, h)
        crossed_responses(browser, Path(tmp) / 'crossed.sqlite')
        move_decision(browser, Path(tmp) / 'move.sqlite')
        new_action_decision(browser, Path(tmp) / 'single.sqlite')
        browser.close()
    print('PASS real chat with scripted replies, waiting interaction, journal receipt and the same words without changes')
    print('PASS approval starts at its heading, scoped old and proposed values, reject keeps v1 and confirm writes v2')
    print('PASS faster approval removes only its own waiting control while the next message stays queued')
