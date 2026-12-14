"""Direct event editing, no working model and no personal calendar."""
import os
import datetime as dt
from pathlib import Path
import shutil
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/"modules")]
from gateway import GatewayBusiness
from server import make_server
from service import uid


def check(server,b,out,p):
    errors,writes=[],[]
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.set_default_timeout(10000)
    day=b.today()
    tomorrow=str(dt.date.fromisoformat(day)+dt.timedelta(days=1))

    def intercept(route):
        writes.append(route.request.post_data_json)
        if len(writes)==1:
            assert route.fetch().ok
            route.abort()
        else:
            route.continue_()
    p.route("**/api/command",intercept)
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")

    def shot(name):
        assert p.evaluate("""() => [...document.querySelectorAll(
          'main,.mind-day,.mind-day-top,#sheet,.event-editor,.event-clock,.event-copy,.event-info'
        )].every(el=>el.clientWidth===0 || el.scrollWidth<=el.clientWidth+2)"""),name
        p.screenshot(path=str(out/(name+".png")),animations="disabled")

    p.tap('[data-nav="plan"]')
    p.tap('[data-new-event="0"]')
    assert p.input_value("#startDate")==p.input_value("#endDate")==day
    assert p.input_value("#startTime")==p.input_value("#endTime")==""
    p.fill("#eventTitle","夜间场地交接")
    p.fill("#startTime","23:10")
    assert p.is_disabled("#eventSave")
    p.fill("#endTime","01:25")
    assert p.is_disabled("#eventSave") and "结束" in p.inner_text("#eventMessage")
    p.fill("#endDate",tomorrow)
    p.fill("#eventWhere","小剧场")
    p.fill("#eventNote","从侧门进，带上钥匙。")
    shot("overnight")
    p.keyboard.press("Escape")
    assert "未保存" in p.inner_text("#eventMessage") and not writes
    p.tap("#eventSave")
    edit=p.locator("[data-edit-event]")
    edit.wait_for()
    assert len(writes)==1 and writes[0]["type"]=="createCalendar"
    row,=b.rows("SELECT * FROM calendar_events")
    assert row["starts_at"]==day+"T23:10:00+08:00" and row["ends_at"]==tomorrow+"T01:25:00+08:00"
    assert len(b.projection()["schedules"])==2
    assert "23:10" in p.inner_text(".event-info") and "24:00" in p.inner_text(".event-info")
    shot("created")
    p.reload()
    p.tap('[data-nav="plan"]')
    p.tap('[data-day="1"]')
    p.locator(".event-info").filter(has_text="01:25").wait_for()
    assert "00:00" in p.inner_text(".event-info")
    p.set_viewport_size({"width":320,"height":640})
    edit.tap()
    assert p.input_value("#startDate")==day and p.input_value("#endDate")==tomorrow
    assert p.input_value("#startTime")=="23:10" and p.input_value("#endTime")=="01:25"
    assert p.input_value("#eventWhere")=="小剧场" and "钥匙" in p.input_value("#eventNote")
    p.fill("#eventWhere","二楼排练室")
    assert p.is_disabled("#eventRemove")
    shot("second-day")
    p.tap("#eventSave")
    p.locator(".event-info").filter(has_text="二楼排练室").wait_for()
    event,=b.rows("SELECT * FROM calendar_events")
    assert row["id"]==event["id"] and event["starts_at"]==row["starts_at"] and event["ends_at"]==row["ends_at"]
    assert "startsLocal" not in writes[-1] and "endsLocal" not in writes[-1]
    assert all(s["location"]=="二楼排练室" and "钥匙" in s["note"] for s in b.projection()["schedules"])
    print("PASS no invented times, lost response, both slices, one edit, preserve unedited fields")
    edit.tap()
    p.fill("#endTime","00:40")
    p.fill("#eventNote","")
    p.tap("#eventSave")
    p.locator(".event-info").filter(has_text="00:40").wait_for()
    assert all(s["note"] is None and s["location"]=="二楼排练室" for s in b.projection()["schedules"])
    assert writes[-1]["endsLocal"]==tomorrow+"T00:40" and "startsLocal" not in writes[-1]
    edit.tap()
    p.tap("#eventRemove")
    shot("confirm-cancel")
    p.tap("#keepEvent")
    assert len(writes)==3 and len(b.projection()["schedules"])==2
    edit.tap()
    p.fill("#eventTitle","不能覆盖新变化")
    b.command("editCalendar",{"calendarId":row["id"],"title":"新的活动名称"},uid(),b.rev())
    p.tap("#eventSave")
    p.locator("#eventMessage").filter(has_text="更新").wait_for()
    assert p.is_disabled("#eventSave")
    p.tap("#eventBack")
    p.locator(".event-info").filter(has_text="新的活动名称").wait_for()
    edit.tap()
    p.tap("#eventRemove")
    p.tap("#cancelEvent")
    edit.wait_for(state="detached")
    assert not b.projection()["schedules"]
    assert b.c.execute("SELECT status FROM calendar_events").fetchone()[0]=="cancelled"
    assert not b.rows("SELECT id FROM ai_jobs") and not b.rows("SELECT id FROM raw_inputs")
    assert not errors,errors
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not b.rows("PRAGMA foreign_key_check")
    print("PASS explicit time edit, clear note, cancel/keep, stale write protected, no AI jobs")


with tempfile.TemporaryDirectory() as folder:
    db = Path(folder)/"demo.sqlite"
    shutil.copyfile(ROOT/"weibu-v0.10.sqlite",db)
    out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
    out.mkdir(parents=True,exist_ok=True)
    server = make_server(db,model=None)
    b = GatewayBusiness(db)
    threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            try:
                check(server,b,out,page)
            except Exception:
                page.screenshot(path=str(out/"interrupted.png"),animations="disabled")
                raise
            finally:
                browser.close()
    finally:
        b.c.close()
        server.shutdown()
        server.server_close()
