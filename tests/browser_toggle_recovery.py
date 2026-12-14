"""Unconfirmed tap, background queue poll, then retry. Only disposable loopback data."""
import os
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
    item = b.command("createItem",dict(title="参展"),uid(),b.rev())["itemId"]
    a = b.command("createAction",dict(title="确认摊位号",itemId=item,minutes=5),uid(),b.rev())["actionId"]
    b.command("schedule",dict(day=b.today(),actionIds=[a],baseline=True),uid(),b.rev())
    writes = []
    lost = []
    def missing(route):
        lost.append("missing")
        route.abort()
    def write(route):
        writes.append(route.request.post_data_json)
        if len(writes) in (1,2,3,5):
            assert route.fetch().ok  # committed, original response doesn't reach the UI
            route.abort()
        else:
            route.continue_()
    p.set_default_timeout(7500)
    p.route("**/api/command",write)
    p.route("**/api/command-status?*",missing)
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")
    mark = p.locator(f'[data-check="{a}"]')

    def pressed(value):
        p.wait_for_function("""v=>document.querySelector('[data-check]')?.getAttribute('aria-pressed')===v""",
                            arg=str(value).lower())

    def lose(now):
        with p.expect_event("requestfailed",predicate=lambda r:"command-status" in r.url):
            mark.click()
        p.wait_for_function("()=>!document.querySelector('[data-check]').disabled")
        assert b.one("actions",a)["status"]==("completed" if now else "pending")

    pressed(False)
    for count,now in [(1,True),(2,False)]:
        lose(now)
        # The new UI shows the refreshed fact immediately and makes the next
        # tap an acknowledgement. It must send no opposite command.
        p.evaluate("async()=>{await window.WeibuQueueUI.poll(true);await window.weibuData.refresh(true)}")
        pressed(now)
        assert "知道了" in p.locator(".recover-check").inner_text()
        mark.click()
        pressed(now)
        assert len(writes)==count and len(lost)==count
        assert len(b.rows("SELECT kind FROM execution_events"))==count
    print("PASS a refreshed queue cannot turn either immediate retry into its opposite")
    p.route("**/api/state",lambda route:route.abort())
    lose(True)
    assert "重试完成" in p.locator(".recover-check").inner_text()
    mark.click()
    pressed(True)
    assert len(writes)==4 and writes[-1]==writes[-2]
    assert len(b.rows("SELECT kind FROM execution_events"))==3
    p.unroute("**/api/state")
    lose(False)
    pressed(False)  # idle refresh reconciles even without another command
    assert len(writes)==5 and len(lost)==4
    assert len(b.rows("SELECT kind FROM execution_events"))==4
    mark.click()
    pressed(False)
    assert len(writes)==5
    mark.click()
    pressed(True)
    assert len(writes)==6 and len(b.rows("SELECT kind FROM execution_events"))==5
    assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
    p.screenshot(path=str(out/"recovered.png"),animations="disabled")
    print("PASS same-op retry without a newer snapshot, idle recovery and event count")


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
