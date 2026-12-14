"""Dense, genuine plans in a disposable calendar. No network model or user data."""
import datetime as dt
import os
import tempfile
from contextlib import closing
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from browser_river_pages import command
from browser_week import GatewayBusiness, aligned, build_fixture, build_week, rows, session


def filled_week(db):
    data = build_week(db)
    business = GatewayBusiness(db)
    with closing(business.c):
        start = dt.date.fromisoformat(data['today'])

        def day(n):
            return (start+dt.timedelta(days=n)).isoformat()

        def write(kind, **payload):
            return command(business,kind,**payload)

        meetings = [
            ('晨间合唱排练', '07:20', '08:00'),
            ('校对《沿江口述史》的版式、底片目录和最后两页的人名索引', '08:25', '09:30'),
            ('等候装裱师送画', '10:30', '11:10'),
            ('口述访谈 · 南岸渡口', '11:00', '11:50'),
            ('午餐', '12:00', '13:10'),
            ('去工作室看打样', '14:10', '15:25'),
            ('接小朋友放学', '16:30', '17:00'),
            ('去礼堂布置座位', '17:40', '18:20'),
            ('周末小型音乐会', '19:00', '21:00'),
            ('给苏老师打电话', '21:30', '21:50'),
        ]
        for title,a,b in reversed(meetings):
            write('createCalendar',title=title,startsAt=f'{day(0)}T{a}:00+08:00',
                  endsAt=f'{day(0)}T{b}:00+08:00',timezone='Asia/Shanghai')
        names = ['口述史编印','春季合唱','新居收纳','沿江写生','乡村乐坊','小提琴日课',
                 '河岸夜游','社区换书','彩色玻璃工坊试作与下一季展陈讨论','周末放映']
        entries = [
            ['整理老码头四位船工的访谈资料，逐段标清拍摄时间、地点和参与者，另存下次校订版',
             '请陈老师核对索引','给封面留出装订边'],
            ['标出换气的位置','哼唱第二段','把和声录下来'],
            ['量书架的高度','收好旧唱片','装好窗帘'],
            ['带上画夹','备好炭笔','选一张灰纸'],
            ['练琴','给排练厅打电话','带上琴谱'],
            ['整理琴弓','慢练第一节','录一遍完整曲子'],
            ['确认轮渡班次','看天气预报','问小晗几点回家'],
            ['确认名单','选出三本旧书','写上赠言'],
            ['剪裁图纸','对着窗户验色','记下尺寸'],
            ['问问大家想看什么','取投影仪','贴好海报'],
        ]
        projects = [write('createItem',title=name)['itemId'] for name in names]
        for k,owner in enumerate(projects):
            tasks = [{'title':name,'minutes':15+i*5} for i,name in enumerate(entries[k])]
            tasks[0].update(completionCriterion='留一份纸稿和便于分享的电子稿' if k==0 else '做好记录',
                            note='保留这些细节。' * (27 if k==0 else 1))
            ids = write('decompose',itemId=owner,actions=tasks)['actionIds']
            write('schedule',day=day(0 if k<3 else 1 if k<7 else 2),actionIds=ids,baseline=False)
        # A date cannot mix an active rough plan with concrete units.
        data['far'] = day(4)
        later = write('createItem',title='留给下一周的陶艺课')['itemId']
        wait = write('createItem',title='外婆的旧相册',outcome='装订成册')['itemId']
        data['wait'] = wait
        paused = next(t for t in business.projection()['tasks'] if t['status']=='suspended')
        data['pause'] = paused['id']
        directions = [
            (0,3,'和印厂确认印张与校样'),(0,4,'和印厂确认印张与校样'),(0,5,'和印厂确认印张与校样'),
            (1,3,'先听别的声部'),(1,4,'再回到自己的旋律'),(1,6,'跟钢琴试唱一次'),
            (2,3,'安放旧物'),(2,4,'安放旧物'),(2,5,'安放旧物'),
            (3,4,'画一段水边的屋檐'),(3,5,'画一段水边的屋檐'),
            (4,5,'定下夏天的曲目'),(5,6,'拉给家人听'),(6,3,'选出两条安静的路线'),
            (7,4,'给留在图书馆的书重新找到愿意接着读下去的人，问问孩子们想读的故事'),
            (8,6,'试一次晨光下的悬挂效果'),(9,5,'在社区放映室试片'),
        ]
        commands = [{'type':'setDirection','payload':{'day':day(n),'itemId':projects[k],'text':s}}
                    for k,n,s in directions]
        commands.extend([
            {'type':'setDirection','payload':{'day':day(6),'itemId':later,'text':'看看手捏杯的泥样'}},
            {'type':'waitForFeedback','payload':{'itemId':wait,'question':'先从哪一本开始整理？'}},
        ])
        message,_,_ = business.save_input({'text':'先存下这周的方向。','expectedRevision':business.rev()})
        job = business.claim(message['jobId'])
        business.commit_proposal(job,{'commands':commands,'reply':'已经记录。','reason':'合成测试'})
        projection = business.projection()
        assert len(projection['directions']) == 25
        assert len([s for s in projection['schedules'] if s['date']==day(0)]) == 12
        return data


def exercise(page,db,data):
    at = page.locator
    at('[data-nav=plan]').tap()
    expect(at('.calendar-times .event')).to_have_count(12)
    expect(at('.calendar-times .event time').first).to_have_text('07:20–08:00')
    expect(at('.calendar-times .event.parallel')).to_have_count(6)
    expect(at('.hours i')).to_have_count(12)
    expect(at('.ordered')).to_have_count(14)
    at('#plan-date').fill(data['today'])
    at('[data-view=matrix]').tap()
    strip = at('.matrix-scroll')
    expect(at('.matrix-group')).to_have_count(14)
    expect(at('.matrix-hint')).to_have_count(19)
    expect(at('.matrix-cell[rowspan="3"] .matrix-hint')).to_contain_text(['印厂','安放旧物'])
    expect(at('.matrix-cell[rowspan="2"] .matrix-hint')).to_have_count(2)
    expect(at('.matrix-hint').filter(has_text='安放旧物')).to_have_count(1)
    expect(at('.matrix-group').nth(12)).to_contain_text('陶艺课')
    expect(at('.matrix-group').last).to_have_text('独立行动')
    expect(at('.matrix-action')).to_have_count(39)
    strip.press('ArrowRight')
    expect(at('.matrix-position')).to_contain_text('事项 2–')
    card = at('.matrix-action').filter(has_text='校订版')
    stack = card.locator('..').locator('[data-stack]')
    expect(stack).to_contain_text('另 2 项')
    expect(card.locator('..').locator('.matrix-tail')).to_be_hidden()
    stack.tap()
    expect(card.locator('..').locator('.matrix-tail')).to_be_visible()
    card.tap()
    reader = at('#matrix-reader')
    expect(reader).to_contain_text('便于分享的电子稿')
    expect(reader).to_contain_text('保留这些细节。'*27)
    expect(reader.locator('[data-trail],.action-parent')).to_have_count(0)
    at('[data-matrix-edit]').tap()
    expect(at('#editTitle')).to_have_value(card.locator('.matrix-title').text_content())
    at('#cancel').tap()
    expect(reader).to_be_visible()
    page.keyboard.press('Escape')
    expect(reader).not_to_be_visible()
    page.evaluate("document.documentElement.style.fontSize='200%'")
    aligned(page)
    strip.press('End')
    expect(at('.matrix-position')).to_contain_text('14 / 14')
    assert at('.matrix-stamp small').evaluate_all('labels=>labels.every(el=>el.offsetWidth<el.closest("th").clientWidth)')
    page.evaluate("document.documentElement.style.removeProperty('font-size')")
    at('[data-view=pool]').tap()
    at('[data-start="'+data['pending']+'"]').tap()
    at('#manualPlanDate').fill(data['far'])
    expect(at('#manualPlanError')).to_contain_text('推进方向')
    expect(at('#manualPlanSave')).to_be_disabled()
    at('#close').tap()
    waiting = at('.pool[data-ref="'+data['wait']+'"]')
    expect(waiting).to_contain_text('先从哪一本开始整理')
    expect(waiting.locator('[data-open-trail]')).to_have_count(0)
    waiting.locator('[data-start]').tap()
    expect(at('#input')).to_have_value('关于「外婆的旧相册」，我想补充：')
    at('#closeChat').tap()
    paused = at('.pool[data-ref="'+data['pause']+'"]')
    expect(paused).to_contain_text('慢车')
    paused.locator('[data-start]').tap()
    at('#keep-hold').tap()
    assert rows(db,'SELECT status FROM items WHERE id=?',(data['pause'],))==[('suspended',)]
    paused.locator('[data-start]').tap()
    at('#resume-subject').tap()
    expect(paused.locator('[data-start]')).to_have_text('起步')
    assert rows(db,'SELECT status,hold_reason FROM items WHERE id=?',(data['pause'],))==[('active',None)]
    assert not rows(db,'SELECT id FROM actions WHERE item_id=?',(data['pause'],))
    print('PASS 12 appointments, 14 actions today, 14 columns, 25 directions, real intervals, reader, question and explicit resume')


def offscreen_drop(page, network, db):
    # The last position is well below the fold. Let the real edge scroll
    # move the list, then drop as soon as the destination is offered.
    at = page.locator
    at('[data-view=day]').tap()
    units = at('.plan-unit')
    expect(units).to_have_count(8)
    page.evaluate("document.documentElement.style.fontSize='160%'")
    before = units.evaluate_all('rows => rows.map(row => row.dataset.unit)')
    grip = units.nth(3).locator('[data-grip]')
    grip.evaluate("e => e.scrollIntoView({block:'center',behavior:'instant'})")
    aligned(page)
    area = at('main')
    bottom, start = area.evaluate('e => [e.getBoundingClientRect().bottom,e.scrollTop]')
    box = grip.bounding_box()
    x, y = box['x'] + box['width']/2, box['y'] + box['height']/2
    touch = page.context.new_cdp_session(page)
    writes = len(network.writes)
    try:
        touch.send('Input.dispatchTouchEvent', {'type':'touchStart','touchPoints':[{'x':x,'y':y}]})
        for step in range(1, 7):
            point = {'x':x,'y':y + (bottom-33-y)*step/6}
            touch.send('Input.dispatchTouchEvent', {'type':'touchMove','touchPoints':[point]})
        expect(at('.order-notice')).to_have_text('移到第 8 位', timeout=35000)
        assert area.evaluate('e => e.scrollTop') > start
        with page.expect_response('**/api/command') as sent:
            touch.send('Input.dispatchTouchEvent', {'type':'touchEnd','touchPoints':[]})
        assert sent.value.ok
    finally:
        touch.detach()
    expect(units.last).to_have_attribute('data-unit',before[3])
    rect = units.last.bounding_box()
    assert rect['y'] + rect['height'] <= bottom
    expect(at('#toast[role=status]')).to_have_text('已移到第 8 位')
    assert at('#toast').evaluate("e => getComputedStyle(e).clipPath !== 'none'")
    assert len(network.writes) == writes + 1
    action = network.writes[-1]
    assert action['type'] == 'reorderPlan' and action['baselineCount'] == 3
    saved = rows(db, "SELECT id FROM plan_units WHERE day=? AND status IN ('scheduled','completed') "
                    "ORDER BY position", (action['day'],))
    assert [r[0] for r in saved] == action['unitIds'] == before[:3]+before[4:]+[before[3]]
    print('PASS large type, edge scroll to a tall neighbour, fully visible landing and one write')


def shifting_dates(browser, db):
    build_fixture(db,'empty')
    b = GatewayBusiness(db)
    with closing(b.c):
        start = dt.date.fromisoformat(b.today())
        due = (start+dt.timedelta(days=6)).isoformat()
        rough = (start+dt.timedelta(days=3)).isoformat()
        subject = command(b,'createItem',title='同一个渡口')['itemId']
        action = command(b,'createAction',itemId=subject,title='问老周借一幅照片')['actionId']
        command(b,'schedule',day=due,actionIds=[action],baseline=False)
        msg,_,_ = b.save_input({'text':'后面想去老渡口。','expectedRevision':b.rev()})
        b.commit_proposal(b.claim(msg['jobId']),{
            'commands':[{'type':'setDirection','payload':{'day':rough,'itemId':subject,'text':'选个时段去录渡船声'}}],
            'reply':'留下了一个方向。','reason':'合成测试'})
    with session(browser,db,390,844,True) as (page,network):
        at = page.locator
        # This session deliberately fails the first state read. The error
        # can arrive after navigation has finished loading the document.
        expect(at('#retryData')).to_be_visible()
        at('#retryData').tap()
        at('[data-nav=plan]').tap()
        at('[data-view=matrix]').tap()
        expect(at('.matrix-later [data-peek="6"]')).to_have_text('问老周借一幅照片')
        expect(at('.matrix-hint')).to_contain_text('选个时段去录渡船声')
        at('[data-concrete="6"]').tap()
        expect(at('.ordered')).to_contain_text('问老周借一幅照片')
        at('#plan-date').fill(rough)
        expect(at('.day-direction')).to_contain_text('选个时段去录渡船声')
        assert not network.messages
    from unittest.mock import patch
    from zoneinfo import ZoneInfo
    class NextDay(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            at = cls.combine(start+dt.timedelta(days=1),dt.time(10,32),tzinfo=ZoneInfo('Asia/Shanghai'))
            return at.astimezone(tz) if tz else at.replace(tzinfo=None)
    with patch('datetime.datetime',NextDay), session(browser,db,320,640,True) as (page,network):
        at = page.locator
        at('#retryData').tap()
        at('[data-nav=plan]').tap()
        at('[data-day="2"]').tap()
        expect(at('.day-direction')).to_contain_text('选个时段去录渡船声')
        at('[data-view=matrix]').tap()
        expect(at('.matrix tbody').first.locator('.matrix-hint')).to_have_count(1)
        expect(at('.matrix-later [data-peek="5"]')).to_have_text('问老周借一幅照片')
        assert not network.messages
    print('PASS exact later date, calendar jump, unchanged direction after one business midnight')


def main():
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as td:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or None)
        db = Path(td)/'dense.sqlite'
        data = filled_week(db)
        with session(browser,db,320,640) as (page,network):
            exercise(page,db,data)
            offscreen_drop(page,network,db)
            assert not network.messages
        shifting_dates(browser,Path(td)/'other.sqlite')
        browser.close()


if __name__=='__main__':
    main()
