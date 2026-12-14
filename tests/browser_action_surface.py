"""Touch through the water, actual action fields and a single cross-page picker.

Synthetic SQLite over our real local server. Page labels are deliberately
checked separately from the context that a delayed model would receive.
"""

import json
import os
import tempfile
from contextlib import closing
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from browser_river_pages import baseline, command
from browser_week import GatewayBusiness, aligned, build_fixture, build_week, rows, session


def press_fab(p, *, move=False):
    box = p.locator('#fab').bounding_box()
    cdp = p.context.new_cdp_session(p)
    point = dict(x=box['x']+box['width']/2, y=box['y']+box['height']/2)
    try:
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [point]})
        if move:
            point['x'] -= 33
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [point]})
        p.wait_for_timeout(570)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    finally:
        cdp.detach()
    expect(p.locator('#fab')).to_have_attribute('aria-pressed', 'false' if move else 'true')
    expect(p.locator('#input')).to_have_count(0)


def fields(p, net, db, data):
    at = p.locator
    expect(at('.greeting,.almanac,.today-events,.event-info,.row-context')).to_have_count(0)
    expect(at('.landing [data-boat]')).to_have_count(1)
    expect(at('.landing [data-berth]')).to_have_count(2)
    expect(at('.fold-total')).to_have_count(0)
    expect(at('.task.done [data-field],.task.done [data-detail-edit]')).to_have_count(0)
    mark = at('.landing [data-berth]').first.bounding_box()
    p.touchscreen.tap(mark['x']+mark['width']/2, mark['y']+mark['height']/2)
    expect(at('.task.located')).to_have_count(1)
    assert not net.writes and not net.messages
    original = baseline(db, data['today'])
    key = data['unknown']
    solo = at(f'.task[data-ref="{key}"]')
    expect(solo).to_have_text('下楼扔垃圾',use_inner_text=True)
    solo.locator('summary').tap()
    expect(solo.locator('.action-parent,[data-trail]')).to_have_count(0)
    expect(solo.locator('.empty-field')).to_have_count(3)
    name = '带纸箱下楼'
    noun = '纸箱送进回收桶'
    note = '门边那一摞\n袋子留着下次用。'
    for field, value, part in [
        ('Title', name, 'title'), ('Criterion', noun, 'completionCriterion'),
        ('Note', note, 'note'), ('Min', '12', 'minutes'),
    ]:
        if field == 'Title':
            solo.locator('.task-name').tap()
        else:
            solo.locator(f'[data-field={field}]').tap()
        expect(at('#sheet')).to_have_attribute('data-mode', 'field')
        expect(at('#sheet .edit-field:visible')).to_have_count(1)
        box = at('#edit' + field)
        expect(box).to_be_focused()
        expect(at('#saveEdit')).to_be_disabled()
        if field == 'Note':
            # The new note is anchored to the trigger even after a keyboard resize.
            p.set_viewport_size(dict(width=320, height=308))
        box.fill(value)
        if field == 'Note':
            p.keyboard.press('Escape')
            expect(at('#editWarning')).to_be_visible()
            expect(box).to_be_in_viewport()
            expect(at('#saveEdit')).to_be_in_viewport()
            net.fail_next = '/api/command'
            at('#saveEdit').tap()
            expect(at('#editWarning')).to_be_visible()
            expect(box).to_have_value(note)
            expect(at('#saveEdit')).to_be_enabled()
        if field == 'Min':
            box.press('Enter')
        else:
            at('#saveEdit').tap()
        expect(at('#saveEdit')).to_have_count(0)
        assert net.writes[-1]['type'] == 'editAction'
        assert set(net.writes[-1]) == {'type','opId','expectedRevision','actionId',part}
        assert str(net.writes[-1][part]) == value
        if field == 'Note':
            assert net.writes[-1] == net.writes[-2]
            p.set_viewport_size(dict(width=320, height=568))
        expect(solo.locator('details')).to_have_js_property('open', True)
        aligned(p)
    expect(solo.locator('.empty-field')).to_have_count(0)
    assert rows(db, """SELECT title,completion_criterion,note,estimated_minutes
                       FROM actions WHERE id=?""", (key,)) == [(name,noun,note,12)]
    at('[data-nav=plan]').tap()
    ordered = at(f'.ordered[data-ref="{key}"]')
    expect(ordered.locator('.fact-time')).to_have_text('12 分钟')
    ordered.locator('button.fact-time').tap()
    at('#editMin').fill('')
    at('#saveEdit').tap()
    expect(ordered.locator('.fact-time')).to_have_count(0)
    assert net.writes[-1]['minutes'] is None
    at('[data-view=matrix]').tap()
    expect(at('.matrix-group').last).to_have_text('独立行动')
    expect(at('.matrix-group').last.locator('[data-ref],button')).to_have_count(0)
    expect(at(f'.matrix-separate [data-ref="{key}"]')).to_contain_text(name)
    at('[data-view=day]').tap()
    at('[data-nav=today]').tap()
    solo.locator('summary').tap()
    expect(solo.locator('.action-parent,[data-trail]')).to_have_count(0)
    expect(solo.locator('.empty-field')).to_have_count(1)
    solo.locator('[data-field="Note"]').tap()
    at('#editNote').fill('另一个草稿')
    b = GatewayBusiness(db)
    with closing(b.c):
        command(b, 'editAction', actionId=key, note='来自另一处的更改')
    p.evaluate('refreshBusiness()')
    at('#saveEdit').tap()
    expect(at('#editWarning')).to_contain_text('数据已更新')
    expect(at('#editNote')).to_have_value('另一个草稿')
    at('#cancel').tap()
    assert rows(db, 'SELECT note, estimated_minutes FROM actions WHERE id=?', (key,)) == [('来自另一处的更改',None)]
    assert baseline(db, data['today']) == original
    assert not net.messages and len(net.writes) == 6
    print('PASS touch a fold, one field per patch, no invented subject, keyboard, retry, plan and stale edit')


def cite(p, net, db, data):
    at = p.locator
    entry = at('#fab')
    expect(at('.task')).to_have_count(5)
    # Exercise both ways of picking up the envelope before any action
    # has loaded. Cancelling a pending pick must still take effect.
    net.delayed = '/api/state'
    with p.expect_request('**/api/state'):
        p.reload()
    try:
        expect(at('.data-loading')).to_be_visible()
        entry.press('Shift+Enter')
        expect(entry).to_have_attribute('aria-pressed','true')
        expect(at('#selection-count')).to_have_text('正在读取可引用的内容')
        entry.press('Shift+Enter')
        expect(at('#hint')).to_be_hidden()
        press_fab(p)
        expect(at('#picked .chip')).to_have_count(0)
    finally:
        net.resume()
    expect(at('.task.selectable-ref')).to_have_count(5)
    at('.task').first.tap()
    expect(at('.task.chosen')).to_have_count(1)
    expect(at('#picked .chip')).to_have_count(1)
    at('#cancel-selection').tap()
    expect(entry).to_have_attribute('aria-pressed','false')
    assert not net.writes and not net.messages
    print('PASS delayed startup, keyboard cancellation, held envelope, one real reference without a write')
    expect(at('.task [data-open-chat]')).to_have_count(0)
    press_fab(p, move=True)
    at('.task.next summary').tap()
    at('.task.next [data-trail]').tap()
    expect(at('.thread-subject')).to_contain_text('街巷影集')
    expect(at('#journey [data-open-chat]')).to_have_count(0)
    press_fab(p)
    group = at('.thread-subject').get_attribute('data-ref')
    at('.thread-subject').tap()
    at('.trail-step[aria-current]').tap()
    expect(at('#picked .chip')).to_have_count(2)
    at('#closeTrail').tap()
    expect(at('.task.next')).to_have_attribute('aria-pressed', 'true')
    expect(at('.subject-shelf .chosen')).to_have_text('事项街巷影集')
    expect(at('.task.next').get_by_role('button')).to_have_count(0)
    at('[data-nav=plan]').tap()
    at('.day-reference').tap()
    at('.event').first.tap()
    expect(at('.ordered.chosen')).to_have_count(1)
    at('[data-view=matrix]').tap()
    expect(at('.matrix-stamp.chosen')).to_have_count(1)
    expect(at('.matrix-action.chosen')).to_have_count(1)
    head = at('.matrix-group .chosen')
    expect(head.locator('.ref-indicator svg')).to_be_visible()
    assert head.evaluate("""s => {
        const clip = s.closest('.matrix-scroll').getBoundingClientRect();
        const mark = s.querySelector('.ref-indicator').getBoundingClientRect();
        return mark.top >= clip.top && mark.bottom <= clip.bottom;
    }""")
    # Selecting the same item elsewhere toggles it. It cannot be submitted twice.
    head.tap()
    expect(at('#picked .chip')).to_have_count(3)
    at(f'.matrix-group [data-ref="{group}"]').tap()
    expect(at('#picked .chip')).to_have_count(4)
    at('[data-nav=growth]').tap()
    at('.garden-title').tap()
    at('[data-grow-day="5"]').tap()
    at('.memory-entry').first.tap()
    at('.growth-pref').first.tap()
    expect(at('#picked .chip')).to_have_count(7)
    at('#picked .ref-label').last.tap()
    expect(at('#picked [aria-expanded=true]')).to_have_count(1)
    at('#picked .ref-label').last.tap()
    entry.tap()
    expect(at('#refs .chip')).to_have_count(7)
    at('#input').fill('这些事有什么关系？')
    choose = at('[data-choose-refs]:visible').first
    choose.tap()
    at('#picked [data-remove]').first.tap()
    expect(at('#picked .chip')).to_have_count(6)
    at('[data-nav=today]').tap()
    at('#cancel-selection').tap()
    expect(at('#input')).to_have_value('这些事有什么关系？')
    expect(at('#refs .chip')).to_have_count(7)
    choose.tap()
    at('.subject-shelf [data-type=date]').tap()
    entry.tap()
    expect(at('#refs .chip')).to_have_count(6)
    with p.expect_response('**/api/chat-submit') as response:
        at('#send').tap()
    assert response.value.ok
    submitted, = net.messages
    assert [r['type'] for r in submitted['refs']] == ['action','event','group','period','action','preference']
    assert submitted['refs'][0]['id'] == data['edit']
    assert submitted['refs'][2]['id'] == group
    assert not submitted['context'].get('entry')
    saved = json.loads(rows(db, 'SELECT refs_json FROM chat_context ORDER BY rowid DESC LIMIT 1')[0][0])
    assert [r['type'] for r in saved] == ['action','calendar','item','period','action','knowledge']
    assert not net.writes
    at('#closeChat').tap()
    press_fab(p)
    at('.task').first.tap()
    entry.tap()
    at('#input').fill('只留文字')
    choose.tap()
    at('#picked [data-remove]').tap()
    expect(entry).to_have_accessible_name('确认移除全部引用')
    entry.tap()
    expect(at('#refs .chip')).to_have_count(0)
    expect(at('#input')).to_have_value('只留文字')
    at('#closeChat').tap()
    assert len(net.messages) == 1
    print('PASS real hold, gesture cancellation, trail, matrix, calendar, growth, remove all and draft rollback')


def eight_steps(browser, db):
    build_fixture(db,'empty')
    b = GatewayBusiness(db)
    with closing(b.c):
        day = b.today()
        ids = []
        for title in ['下楼扔垃圾','投递明信片','交回工作室的钥匙','帮邻居浇水','拍下河滩的日落',
                      '清洗画笔','到打印店取相片','给社团的朋友带一本地图册']:
            key = command(b,'createSingleAction',title=title)['actionId']
            command(b,'schedule',actionIds=[key],day=day,baseline=True)
            ids.append(key)
    with session(browser, db, 320,568) as (p,net):
        at = p.locator
        expect(at('.landing [data-berth]')).to_have_count(8)
        expect(at('.fold-total,.goal-line,[data-trail]')).to_have_count(0)
        keys = at('.landing [data-berth]').evaluate_all("a=>a.map(b=>b.dataset.berth)")
        assert keys == [r[0] for r in baseline(db, day)]
        for width, height in ((320,568), (568,320), (390,844), (768,1024)):
            p.set_viewport_size(dict(width=width,height=height))
            at('main').evaluate('e=>e.scrollTop=0')
            aligned(p)
            # No duplicate fold, no crossing the water's edge. Coordinates are
            # normalized to the live scene so this also covers the tablet cap.
            result = at('.landing .river-scene').evaluate("""scene=>{
                const rect = scene.getBoundingClientRect();
                const marks = [...scene.querySelectorAll('[data-berth]')].map(s=>{
                    const r=s.getBoundingClientRect();
                    return {x:r.left+r.width/2,y:r.top+r.height/2,w:r.width};
                });
                return marks.every(({x,y,w},i)=>
                    x-w*.4>=rect.left && x+w*.4<=rect.right && y-w*.24>rect.top && y+w*.15<=rect.bottom &&
                    marks.every((r,k)=> i===k || Math.abs(r.x-x)>(w+r.w)*.35 || Math.abs(r.y-y)>(w+r.w)*.18));
            }""")
            assert result, (width,height)
        p.set_viewport_size(dict(width=320,height=568))
        for index in [6,0]:
            at(f'[data-check="{ids[index]}"]').tap()
            expect(at(f'[data-boat="{keys[index]}"]')).to_have_count(1)
        expect(at('.landing [data-berth]')).to_have_count(6)
        expect(at('.pocket-fold.lit')).to_have_count(2)
        at('[data-nav=plan]').tap()
        at('[data-view=matrix]').tap()
        expect(at('.matrix-group')).to_have_text('独立行动')
        expect(at('.matrix-separate .matrix-action')).to_have_count(8)
        expect(at('.matrix-group [data-ref],.matrix-group button')).to_have_count(0)
        at('#fab').press('Shift+Enter')
        expect(at('.matrix-action.selectable-ref')).to_have_count(8)
        p.evaluate("document.documentElement.style.fontSize='200%'")
        at('.matrix-action').last.tap()
        expect(at('.matrix-action.chosen')).to_have_count(1)
        aligned(p)
        assert len(net.writes)==2
    print('PASS eight single actions, out of order, one independent lane and 200% text')


def main():
    with sync_playwright() as host, tempfile.TemporaryDirectory() as folder:
        browser = host.chromium.launch(executable_path=os.getenv('CHROMIUM') or None)
        try:
            for case, w, h in ((fields,320,568), (cite,390,844)):
                db = Path(folder) / (case.__name__+'.sqlite')
                data = build_week(db)
                with session(browser, db, w, h) as (p, net):
                    case(p, net, db, data)
            eight_steps(browser,Path(folder)/'eight.sqlite')
        finally:
            browser.close()


if __name__ == '__main__':
    main()
