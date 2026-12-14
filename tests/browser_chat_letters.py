"""A letter can travel across pages. Its text and files stay in one thread.

Use real Chromium, loopback API, journal and SQLite. Only the provider's
reply and, where stated, transport interruptions are supplied by this test.
"""
import base64
import json
import os
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from browser_riverside import skim
from browser_week import aligned, build_week, rows, session


def pull(p, moves, *, cancel=False):
    box = p.locator('#fab').bounding_box()
    cdp = p.context.new_cdp_session(p)
    x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2

    def emit(name, points):
        cdp.send('Input.dispatchTouchEvent', {'type': 'touch' + name, 'touchPoints': points})

    try:
        emit('Start', [dict(x=x, y=y)])
        for dx, dy in moves:
            emit('Move', [dict(x=x + dx, y=y - dy)])
        emit('Cancel' if cancel else 'End', [])
    finally:
        cdp.detach()


def entry_and_navigation(browser, db):
    build_week(db)
    with session(browser, db, 390, 844) as (p, net):
        at = p.locator
        expect(at('.landing')).to_be_visible()
        # Without a touchmove guard, a browser fling can swallow the first
        # tap inside the new sheet, despite a correctly visible close control.
        for dx, dy in [(5, 23), (37, 7)]:
            pull(p, [(dx, dy)])
            expect(at('#input')).to_have_count(0)
        pull(p, [(0, 54)], cancel=True)
        pull(p, [(0, 52), (3, 2)])
        expect(at('#input')).to_have_count(0)
        expect(at('#fab')).to_have_attribute('aria-pressed', 'false')
        pull(p, [(4, 31), (3, 69)])
        at('#closeChat').tap()
        expect(at('#input')).to_have_count(0)
        # Actual taps, then a burst in a single task before any native
        # transition callback can run. Never resurrect an older destination.
        at('[data-nav=plan]').tap()
        expect(at('.dates')).to_be_visible()
        at('[data-nav=growth]').tap()
        expect(at('.garden')).to_be_visible()
        skim(p, at('.river-dates'), True)
        expect(at('[data-reach="0"]:enabled').first).to_be_visible()
        p.evaluate("""() => { for (const page of ['plan','today','growth','plan','today'])
          document.querySelector('[data-nav="'+page+'"]').click(); }""")
        expect(at('.landing')).to_be_visible()
        expect(at('[data-nav=today]')).to_have_attribute('aria-current', 'page')
        expect(at('html')).not_to_have_attribute('data-turn', 'back')
        expect(at('#page')).to_have_count(1)
        at('#fab').tap()
        at('#input').fill('想在这里停一下')
        at('#help').tap()
        expect(at('#chatHelp')).to_contain_text('直接拖动左边的序号')
        expect(at('#chatHelp')).to_contain_text('只在本次打开期间保留')
        expect(at('#input')).to_be_hidden()
        p.keyboard.press('Escape')
        expect(at('#input')).to_have_value('想在这里停一下')
        p.keyboard.press('Escape')
        p.emulate_media(reduced_motion='reduce')
        pull(p, [(2, 18), (1, 64)])
        expect(at('#input')).to_have_value('想在这里停一下')
        assert not at('#sheet').evaluate('(s) => s.getAnimations().length')
        at('#closeChat').tap()
        at('[data-nav=plan]').tap()
        assert p.evaluate("!document.documentElement.dataset.turn && !document.getElementById('page').getAnimations().length")
        assert net.writes == net.messages == []
        assert not rows(db, 'SELECT id FROM raw_inputs')
        aligned(p)
    print('PASS tap, cancelled/retracted/fast upward pull, next tap, interrupted navigation, local help and reduced motion')


def shelf(p, target):
    p.locator('#chatThreads').tap()
    p.locator('[data-conversation="' + target + '"]').tap()
    expect(p.locator('#threadPanel')).to_be_hidden()


def messages_and_files(browser, db):
    build_week(db)
    sent = []
    title = '去石桥拍一张日出'

    def model(messages, tools):
        sent.append(list(messages))  # The gateway appends tool calls after this return.
        if len(sent) != 2:
            return {'content': '收到这句话。'}
        args = {
            'commands': [{'type': 'createSingleAction', 'payload': {'title': title}}],
            'reply': '记录新行动。', 'reason': '按用户要求参考文稿',
        }
        return {'content': None, 'tool_calls': [{'id': 'note', 'type': 'function', 'function': {
            'name': 'apply_changes', 'arguments': json.dumps(args)}}]}

    with session(browser, db, 390, 844, model=model) as (p, net):
        at = p.locator
        image = dict(name='水面.png', mimeType='image/png', buffer=at('.river-scene').first.screenshot())
        paper = dict(name='手记.pdf', mimeType='application/pdf', buffer=p.pdf(page_ranges='1'))
        memo = '桥上有一只燕子🎐\n<strong>保留原文</strong>'
        note = dict(name='桥边 <北> 🎐.md', mimeType='text/markdown', buffer=memo.encode())
        at('#fab').tap()
        at('#input').fill('今天的雨声')
        at('#send').tap()
        expect(at('[data-queue-reply]')).to_contain_text('收到这句话', timeout=14000)
        at('#input').fill('还想听一首歌。')
        at('#newChat').tap()
        expect(at('#input')).to_have_value('')
        expect(at('[data-queue-reply]')).to_have_count(0)
        at('#fileInput').set_input_files([image, note])
        expect(at('.file-token')).to_have_count(2)
        expect(at('#send')).to_be_disabled()
        at('[data-inspect-file="1"]').tap()
        expect(at('#filePreview p').last).to_have_text(memo)
        expect(at('#filePreview strong')).to_have_count(0)
        p.keyboard.press('Escape')
        at('[data-inspect-file="0"]').tap()
        expect(at('#filePreview img')).to_be_visible()
        at('#filePreview button').tap()
        at('#input').fill('根据这份笔记记下一个行动')
        at('#chatThreads').tap()
        room = at('[data-conversation][aria-pressed=true]').get_attribute('data-conversation')
        assert room.startswith('chat-')
        at('[data-conversation=main]').tap()
        expect(at('#input')).to_have_value('还想听一首歌。')
        expect(at('.file-token')).to_have_count(0)
        expect(at('.msg.user')).to_have_text('今天的雨声')
        shelf(p, room)
        expect(at('#input')).to_have_value('根据这份笔记记下一个行动')
        expect(at('.file-token')).to_have_count(2)
        at('#fileInput').set_input_files(paper)
        expect(at('.file-token')).to_have_count(3)
        at('[data-inspect-file="2"]').tap()
        expect(at('#filePreview')).to_contain_text('完整的 PDF')
        p.keyboard.press('Escape')
        at('#send').tap()
        expect(at('.approval-card')).to_be_visible(timeout=15000)
        expect(at('.message-files > div')).to_have_count(3)
        assert len(sent) == 2
        body = sent[1][-2]['content']
        assert isinstance(body, list) and '今天的雨声' not in json.dumps(sent[1], ensure_ascii=False)
        assert any(memo[:8] in x.get('text', '') for x in body)
        picture, = (x['image_url']['url'] for x in body if x['type'] == 'image_url')
        document, = (x['file'] for x in body if x['type'] == 'file')
        assert picture.startswith(('data:image/png;base64,', 'data:image/jpeg;base64,'))
        assert document['filename'] == paper['name']
        assert base64.b64decode(document['file_data'].split(',', 1)[1]) == paper['buffer']
        assert not rows(db, 'SELECT id FROM actions WHERE title=?', (title,))
        assert rows(db, 'SELECT count(*) FROM chat_parcels') == [(1,)]
        shelf(p, 'main')
        expect(at('.approval-card,.message-files')).to_have_count(0)
        expect(at('#input')).to_have_value('还想听一首歌。')
        at('#chatThreads').tap()
        row = at('[data-conversation="' + room + '"]')
        expect(row).to_contain_text('待确认')
        row.tap()
        at('.approval-card').get_by_text('确认全部', exact=True).tap()
        expect(at('.business-receipt')).to_be_visible(timeout=15000)
        assert len(rows(db, 'SELECT id FROM actions WHERE title=?', (title,))) == 1
        p.reload()
        at('#fab').tap()
        expect(at('.message-files > div')).to_have_count(3)
        expect(at('.business-receipt')).to_be_visible()
        expect(at('.approval-card')).to_have_count(0)
        at('#input').fill('这一句不用带上文稿')
        at('#send').tap()
        expect(at('.msg.assistant').last).to_contain_text('收到这句话', timeout=12000)
        assert len(sent) == 3
        again = json.dumps(sent[2], ensure_ascii=False)
        assert '根据这份笔记记下一个行动' in again
        assert '今天的雨声' not in again and '桥上有一只燕子' not in again
        assert 'data:image/' not in again and 'data:application/pdf' not in again
        assert len(net.messages) == 2
        aligned(p)
    print('PASS two conversations, independent drafts, image, text, PDF, isolated approval, one write and later prompt')


def missing_connection(browser, db):
    build_week(db)
    calls = []

    def answer(messages, tools):
        calls.append(messages[-2]['content'])
        return {'content': '收到了原文。'}

    memo = '两处渡口🎐\n' * 3200
    note = dict(name='渡口🎐.txt', mimeType='text/plain', buffer=memo.encode())
    with session(browser, db, 320, 568, model=answer) as (p, net):
        at = p.locator
        at('#fab').tap()
        at('#newChat').tap()
        at('#input').fill('想整理这份材料。')
        field = at('#fileInput')
        field.set_input_files(dict(name='空.txt', mimeType='text/plain', buffer=b''))
        expect(at('#chatError')).to_contain_text('是空的')
        field.set_input_files([note] * 4)
        expect(at('#chatError')).to_contain_text('最多 3')
        field.set_input_files(dict(name='坏.pdf', mimeType='application/pdf', buffer=b'not a pdf'))
        expect(at('#chatError')).to_contain_text('损坏')
        field.set_input_files(dict(name='冒充图片.jpg', mimeType='image/jpeg', buffer=b'not an image'))
        expect(at('#chatError')).to_contain_text('JPEG')
        field.set_input_files(dict(name='大.txt', mimeType='text/plain', buffer=b'v' * 24001))
        expect(at('#chatError')).to_contain_text('24,000')
        expect(at('.file-token')).to_have_count(0)
        expect(at('#input')).to_have_value('想整理这份材料。')
        field.set_input_files(note)
        expect(at('.file-token')).to_have_count(1)
        assert not rows(db, 'SELECT id FROM raw_inputs')
        p.evaluate("document.documentElement.style.fontSize='175%'")
        p.set_viewport_size({'width': 320, 'height': 320})
        aligned(p)
        assert at('#send').evaluate("""button=>{
          const b=button.getBoundingClientRect();
          return b.bottom<=innerHeight && b.top>=0 && b.right<=innerWidth &&
            document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)?.closest('button')===button;
        }""")
        attempts = []

        def interrupt(route):
            attempts.append(route.request.post_data_json)
            route.fulfill(status=503, json={'error': '测试本机连接中断'})

        p.route('**/api/chat-parcel', interrupt)
        at('#send').tap()
        expect(at('.queue-status[data-phase=local]')).to_be_visible()
        expect(at('#historyNotice')).to_contain_text('保留在本机')
        assert attempts and not calls
        assert not rows(db, 'SELECT id FROM raw_inputs')
        p.set_viewport_size({'width': 320, 'height': 568})
        p.reload()
        at('#fab').tap()
        expect(at('.queue-status[data-phase=local]')).to_be_visible()
        expect(at('.message-files')).to_contain_text(note['name'])
        assert len(attempts) >= 2
        assert all(pending == attempts[0] for pending in attempts)
        p.unroute('**/api/chat-parcel', interrupt)
        p.evaluate("window.dispatchEvent(new Event('online'))")
        expect(at('[data-queue-reply]')).to_contain_text('收到了原文', timeout=12000)
        expect(at('#historyNotice')).to_be_hidden()
        assert len(calls) == 1 and '两处渡口🎐' in calls[0]
        assert rows(db, 'SELECT count(*) FROM chat_parcels') == [(1,)]
        assert rows(db, 'SELECT conversation_id FROM raw_inputs') == [(attempts[0]['conversationId'],)]
        assert not p.evaluate("Object.keys(localStorage).some(k=>k.startsWith('weibu-chat-parts-v1:'))")
        assert not net.messages
        aligned(p)
    print('PASS bad/oversize inputs, short keyboard, outage, durable file and thread, same-request replay, cleanup')


def small_composer(browser, db):
    build_week(db)
    with session(browser, db, 320, 568) as (p, net):
        at = p.locator
        at('#fab').press('Shift+Enter')
        for i in (1, 2):
            at('.task').nth(i).tap()
        at('#fab').tap()
        expect(at('#refs .chip')).to_have_count(2)
        field = at('#fileInput')
        field.set_input_files([dict(name=f'周末的安排与清单{i}.md', mimeType='text/markdown',
                                    buffer='周末到江边散步'.encode()) for i in (1, 2)])
        expect(at('.file-token')).to_have_count(2)
        p.evaluate("document.documentElement.style.fontSize='180%'")
        text = '结合这些文档与引用，周末的安排还能更从容一点吗？'
        at('#input').fill(text)
        p.set_viewport_size({'width': 320, 'height': 260})
        field.set_input_files(dict(name='超长.txt', mimeType='text/plain', buffer=b'z' * 24001))
        expect(at('#chatError')).to_contain_text('24,000')
        for width, height in [(320, 260), (568, 240)]:
            p.set_viewport_size({'width': width, 'height': height})
            p.wait_for_function("""() => ['#input','#send','#chatError'].every(selector=>{
              const el=document.querySelector(selector), r=el.getBoundingClientRect();
              return r.top>=0 && r.bottom<=innerHeight && r.width>0 && r.height>0 &&
                el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
            })""", timeout=4000)
            aligned(p)
        expect(at('#input')).to_have_value(text)
        expect(at('.file-token')).to_have_count(2)
        expect(at('#refs .chip')).to_have_count(2)
        at('[data-discard="1"]').tap()
        expect(at('.file-token')).to_have_count(1)
        expect(at('#chatError')).to_be_hidden()
        assert not rows(db, 'SELECT id FROM raw_inputs')
    print('PASS extra-large text, references, files and a validation error keep the composer within the keyboard viewport')


def late_reply(browser, db):
    build_week(db)
    release, started = threading.Event(), threading.Event()

    def model(messages, tools):
        started.set()
        assert release.wait(20)
        return {'content': '这封信在原来的对话里。'}

    with session(browser, db, 390, 844, model=model) as (p, net):
        at = p.locator
        try:
            at('#fab').tap()
            at('#input').fill('慢慢回信')
            at('#send').tap()
            expect(at('.queue-wave')).to_be_visible(timeout=10000)
            assert started.is_set()
            at('#newChat').tap()
            at('#input').fill('新话题草稿')
        finally:
            release.set()
        expect(at('#chatThreads.has-mail')).to_be_visible(timeout=14000)
        expect(at('[data-queue-reply],.msg.user')).to_have_count(0)
        expect(at('#input')).to_have_value('新话题草稿')
        at('#chatThreads').tap()
        main = at('[data-conversation=main]')
        expect(main).to_contain_text('未读')
        main.tap()
        expect(at('[data-queue-reply]')).to_contain_text('这封信在原来的对话里。')
        expect(at('#input')).to_have_value('')
        assert len(net.messages) == 1
    print('PASS changing threads while the model is running never interrupts work or reads another reply')


def main():
    with sync_playwright() as host, tempfile.TemporaryDirectory() as folder:
        browser = host.chromium.launch(executable_path=os.getenv('CHROMIUM') or None)
        try:
            for check in (entry_and_navigation, messages_and_files, missing_connection, small_composer, late_reply):
                check(browser, Path(folder) / (check.__name__ + '.sqlite'))
        finally:
            browser.close()


if __name__ == '__main__':
    main()
