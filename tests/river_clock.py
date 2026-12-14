"""Visible clock, motion, historical windows and deliberate date selection."""
import datetime as dt
import re

from playwright.sync_api import expect

from browser_week import aligned


def light_and_memory(page, net, day):
    at = page.locator
    bank = at('#page .river-scene')
    picture = at('#page .river-print')
    playing = re.compile(r'\briver-playing\b')
    expect(bank).to_have_class(playing)

    def sky(hour, minute):
        now = f'{day}T{hour:02}:{minute:02}'
        page.clock.set_fixed_time(dt.datetime.fromisoformat(now + ':00+08:00'))
        page.evaluate('refreshLight()')
        expect(bank).to_have_attribute('data-light', now)
        return picture.evaluate('c=>Array.from(c.getContext("2d").getImageData(102,5,1,1).data)')

    # The actual pixels, location of the light and uninterrupted paper at midnight.
    night = sky(2, 8)
    sunrise = sky(7, 14)
    x = page.evaluate('riverPrints.get(false).landscape.X')
    morning = sky(10, 24)
    assert len({tuple(night), tuple(sunrise), tuple(morning), tuple(sky(16,57))}) == 4
    assert page.evaluate('riverPrints.get(false).landscape.X') > x + 200
    assert page.evaluate("""() => {
      const day = dateKey(0), a=inkScene(390,292,day,23.999),
            b=inkScene(390,292,dateKey(1),.001);
      return a.moon && b.moon && Math.abs(a.X-b.X)<1 && Math.abs(a.Y-b.Y)<1 &&
        riverLight(day,11.5).sky !== riverLight(day,11).sky;
    }""")
    t = page.evaluate('waterTime')
    for _ in range(25):
        page.wait_for_timeout(80)
        if page.evaluate('waterTime') > t:
            break
    assert page.evaluate('waterTime') > t
    # Change the preference with a river frame still queued. The canvas
    # clock and the CSS animation state must pause and resume in step.
    for attempt in range(3):
        if attempt:
            page.emulate_media(reduced_motion='no-preference')
            expect(bank).to_have_class(playing)
            page.wait_for_function('t => waterTime > t', arg=fixed)
        page.emulate_media(reduced_motion='reduce')
        expect(bank).not_to_have_class(playing)
        fixed = page.evaluate('waterTime')
        page.wait_for_timeout(260)
        assert page.evaluate('waterTime') == fixed
    sky(2, 8)
    at('[data-nav=growth]').tap()
    expect(bank).to_have_attribute('data-light', day+'T02:08')
    expect(bank).not_to_have_class(playing)
    area = bank.bounding_box()
    page.touchscreen.tap(area['x']+80,area['y']+area['height']*.47)
    expect(at('.eddy, .letter-front')).to_have_count(0)
    page.emulate_media(reduced_motion='no-preference')
    expect(bank).to_have_class(playing)
    page.touchscreen.tap(area['x']+86,area['y']+area['height']*.47)
    expect(at('.eddy').first).to_be_attached()
    expect(at('.river-day.active, .letter-front')).to_have_count(0)
    at('[data-grow-day="5"]').tap()
    expect(bank).not_to_have_class(playing)
    expect(at('.print-plate canvas')).to_have_attribute('data-light','07:26')
    sky(21, 33)
    expect(at('.print-plate canvas')).to_have_attribute('data-light','07:26')
    at('#close').tap()
    expect(bank).to_have_class(playing)
    earlier = at('[data-reach="-7"]')
    week = at('.garden-title').get_attribute('data-ref-end')
    end = dt.date.fromisoformat(day)-dt.timedelta(days=7)
    path = '/api/growth-week?end='+end.isoformat()
    net.fail_next = path
    earlier.tap()
    expect(at('#toast')).to_contain_text('没能读到那一周')
    expect(at('.garden-title')).to_have_attribute('data-ref-end',week)
    net.delayed = path
    with page.expect_request('**'+path):
        earlier.tap()
    expect(at('.garden')).to_have_attribute('aria-busy','true')
    # A delayed response cannot open an old week over a newer choice.
    at('[data-grow-day="5"]').tap()
    net.resume()
    expect(at('.garden[aria-busy=true]')).to_have_count(0)
    expect(at('.letter-log')).to_contain_text('给外婆回电话')
    expect(at('.garden-title')).to_have_attribute('data-ref-end',week)
    at('#close').tap()
    earlier.press('Enter')
    expect(at('.garden-title')).to_have_attribute('data-ref-end',end.isoformat())
    expect(at('[data-grow-day="6"]')).to_be_focused()
    expect(bank).to_have_attribute('data-light', day+'T21:33')
    at('#fab').press('Shift+Enter')
    at('.garden-title').tap()
    at('[data-grow-day="5"]').tap()
    at('.memory-date').tap()
    at('.memory-entry').first.tap()
    at('#fab').tap()
    expect(at('#refs .chip')).to_have_count(3)
    expect(at('#refs')).to_contain_text('早市')
    at('#closeChat').tap()
    at('[data-reach="0"]').first.tap()
    expect(at('.garden-title')).to_have_attribute('data-ref-end',week)
    page.set_viewport_size({'width':320,'height':568})
    page.evaluate("document.documentElement.style.fontSize='180%'")
    at('.read-together').scroll_into_view_if_needed()
    assert bank.bounding_box()['y'] + bank.bounding_box()['height'] < 0
    expect(bank).not_to_have_class(playing)
    width = at('.inscription').bounding_box()['width']
    assert width >= 230, width
    assert at('.anthology h2').evaluate(
        'e=>e.clientHeight<1.6*parseFloat(getComputedStyle(e).fontSize)')
    aligned(page)
    assert not net.writes and not net.messages
