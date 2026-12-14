"""An unassigned day is separate from a user's deadline. Verify a real phone-width tap."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/"modules")]
from gateway import GatewayBusiness,init_db
from chat_queue import init_queue
from server import make_server
from service import uid

calls = []


def model(messages,tools):
    import datetime as dt
    record = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
    assert any(t["function"]["name"]=="record_task" for t in tools)
    date = str(dt.date.fromisoformat(record["today"])+dt.timedelta(days=1))
    calls.append(date)
    proposal = dict(title="核对展签",step="拿一张样稿对照原件，圈出差异",doneWhen="已标出差异或确认一致",
                    mandate="帮我建任务",dueAt=date,reason="先检查一张样稿",reply="已设置截止日。")
    return {"content":None,"tool_calls":[{"id":"test","type":"function","function":{
            "name":"record_task","arguments":json.dumps(proposal)}}]}


def run(server,b,out,p):
    errors = []
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.set_default_timeout(12500)
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")

    def shot(name):
        assert p.evaluate("""() => [...document.querySelectorAll(
          '#messages,.msg,.mind-receipt,.mind-options,.mind-date-choice'
        )].every(n=>n.clientWidth===0 || n.scrollWidth<=n.clientWidth+2)"""),name
        p.screenshot(path=str(out/(name+".png")),animations="disabled")

    p.tap("#fab")
    p.fill("#input","明天就得核对展签，帮我建任务。先拆一步，不排时间。")
    p.tap("#send")
    offer = p.locator(".mind-date-choice")
    offer.wait_for()
    assert len(calls)==1 and offer.bounding_box()["height"]>=44
    assert "明天" in p.locator(".msg.assistant").inner_text()
    assert "已设置截止日" not in p.locator(".msg.assistant").inner_text()
    assert b.c.execute("SELECT due_at FROM items").fetchall()[0][0] is None
    shot("capture")
    p.set_viewport_size({"width":320,"height":650})
    offer.scroll_into_view_if_needed()
    shot("small")
    p.fill("#input","我的新草稿")
    offer.tap()
    assert p.input_value("#input")=="我的新草稿" and len(calls)==1
    assert b.c.execute("SELECT due_at FROM items").fetchall()[0][0] is None
    p.fill("#input","")
    offer.tap()
    p.locator(".mind-receipt").nth(1).wait_for()
    assert offer.count()==0 and len(calls)==1
    assert b.c.execute("SELECT due_at FROM items").fetchall()[0][0]==calls[0]
    assert not b.live(calls[0]) and not b.live(b.today())
    p.wait_for_function("() => getComputedStyle(document.querySelector('#toast')).opacity === '0'")
    shot("accepted")
    p.reload()
    p.tap("#fab")
    p.locator(".mind-receipt").nth(1).wait_for()
    assert not offer.count() and len(calls)==1 and not errors,errors
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    print("PASS unresolved day, reserved draft, one tap, deadline only, no inference on tap, no second tap")


model.assistant_protocol = "mind-v1"
with tempfile.TemporaryDirectory() as folder:
    db = Path(folder)/"demo.sqlite"
    shutil.copyfile(ROOT/"weibu-v0.10.sqlite",db)
    out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
    out.mkdir(parents=True,exist_ok=True)
    init_db(db)
    init_queue(db)
    server = make_server(db,model=model)
    server.config = {"endpoint":"https://fixture.invalid/v1/chat/completions","model":"synthetic"}
    b = GatewayBusiness(db)
    threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            try:
                run(server,b,out,page)
            except Exception:
                page.screenshot(path=str(out/"interrupted.png"),animations="disabled")
                raise
            finally:
                browser.close()
    finally:
        b.c.close()
        server.shutdown()
        server.server_close()
