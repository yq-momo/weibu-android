"""Inspect a comparison and tap to fill a single estimate on a phone."""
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
    record = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
    assert record=={"referenceEstimate":{"title":"核对周末放映清单","values":[20,25,20],"hint":20}}
    calls.append(record)
    return {"content":"清单和往常差不多的话，先留 **20 分钟**就好。要是这次多了场次，可以再多留一点。"}


def seed(b):
    import datetime as dt
    from unittest.mock import patch

    def add(name,**p):
        return b.command(name,p,uid(),b.rev())

    def prepare():
        item = add("createItem",title="社区放映会")["itemId"]
        return add("decompose",itemId=item,actions=[dict(title="核对周末放映清单")])["actionIds"][0]

    stamp = dt.datetime.now(dt.timezone.utc)
    class Past(dt.datetime):
        @classmethod
        def now(cls,tz=None):
            return (stamp-dt.timedelta(days=days)).astimezone(tz)
    with patch.object(dt,"datetime",Past):
        for days,value in ((21,20),(14,25),(7,20)):
            action = prepare()
            add("editAction",actionId=action,minutes=value)
            add("complete",actionId=action)
    current = prepare()
    unit = add("schedule",actionIds=[current],day=b.today(),baseline=True)["unitId"]
    return current,unit


def run(server,b,out,p,refs):
    action,unit = refs
    errors = []
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.set_default_timeout(14000)
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")

    def shot(name):
        assert p.evaluate("""() => [...document.querySelectorAll(
          '#messages,.msg,.mind-estimate,.mind-estimate dl,.mind-estimate-set,.mind-receipt,.mind-past-estimate,.mind-past-estimate button'
        )].every(n=>n.clientWidth===0 || n.scrollWidth<=n.clientWidth+2)"""),name
        p.screenshot(path=str(out/(name+".png")),animations="disabled")

    p.locator("#fab").press("Shift+Enter")
    p.locator(".task.selectable-ref").filter(has_text="核对周末放映清单").tap()
    p.tap("#fab")
    p.fill("#input","按以前同样任务的估时，这次留多久比较合适？先别改。")
    p.tap("#send")
    offer = p.locator(".mind-estimate-set")
    offer.wait_for()
    assert p.locator(".mind-estimate dd").all_inner_texts()==["20 分","25 分","20 分"]
    assert len(calls)==1 and b.one("actions",action)["estimated_minutes"] is None
    assert "20 分钟" in offer.inner_text()
    assert p.locator('.msg.assistant strong').filter(has_text='20 分钟').count()==1
    assert '**' not in p.locator('.msg.assistant').inner_text()
    shot("offer")
    p.set_viewport_size({"width":320,"height":650})
    p.locator(".mind-estimate summary").tap()
    offer.scroll_into_view_if_needed()
    assert "实际花了多久" in p.locator(".mind-estimate").inner_text()
    shot("details-small")
    p.fill("#input","先留着我的草稿")
    offer.tap()
    assert p.input_value("#input")=="先留着我的草稿" and len(calls)==1
    assert b.one("actions",action)["estimated_minutes"] is None
    p.fill("#input","")
    offer.tap()
    p.locator(".mind-receipt").filter(has_text="核对周末放映清单").wait_for()
    assert not offer.count() and len(calls)==1
    assert b.one("actions",action)["estimated_minutes"]==20
    assert b.one("plan_units",unit)["status"]=="scheduled"
    assert not b.projection()["preferences"]
    p.set_viewport_size({"width":390,"height":844})
    p.wait_for_function("() => getComputedStyle(document.querySelector('#toast')).opacity === '0'")
    shot("applied")
    p.reload()
    p.locator(".task").filter(has_text="核对周末放映清单").first.wait_for()
    assert len(calls)==1 and b.one("actions",action)["estimated_minutes"]==20
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not errors,errors
    print("PASS inspect comparable estimates, protect current draft, tap one edit and reload without inference")

    def add(name,**payload):
        return b.command(name,payload,uid(),b.rev())
    item = add("createItem",title="社区放映会")["itemId"]
    current = add("decompose",itemId=item,actions=[dict(title="核对周末放映清单")])["actionIds"][0]
    key = add("schedule",actionIds=[current],day=b.today(),baseline=False)["unitId"]
    reads = []
    def observe(route):
        reply = route.fetch()
        assert reply.ok
        reads.append(reply.json()["estimate"])
        route.fulfill(response=reply)
    p.route("**/api/mind-reference",observe)
    p.reload()
    card = p.locator(".task-info").filter(has=p.locator(f'[data-detail-edit="{current}"]'))
    head = card.locator("summary")
    head.wait_for()
    assert not reads
    rev = b.rev()
    head.tap()
    local = card.locator(".mind-past-estimate button")
    local.wait_for()
    assert reads==[dict(minutes=20,values=[20,25,20])] and b.rev()==rev
    assert "填入 20 分钟"==local.inner_text()
    shot("offline")
    p.set_viewport_size({"width":320,"height":640})
    local.scroll_into_view_if_needed()
    shot("offline-small")
    def lose(route):
        assert route.fetch().ok
        route.abort("failed")
    p.route("**/api/mind-controls",lose,times=1)
    local.tap()
    local.wait_for(state="detached")
    assert b.rev()==rev+1 and b.one("actions",current)["estimated_minutes"]==20
    assert b.one("plan_units",key)["status"]=="scheduled" and len(calls)==1
    p.reload()
    head.tap()
    card.locator("[data-detail-edit]").tap()
    assert p.input_value("#editMin")=="20"
    p.fill("#editMin","")
    # Saving the editor restores the expanded detail. No second tap.
    with p.expect_response("**/api/mind-reference") as pending:
        p.tap("#saveEdit")
    assert pending.value.ok
    p.locator("#editMin").wait_for(state="detached")
    assert b.one("actions",current)["estimated_minutes"] is None
    card.locator("details[open] [data-unestimated]").wait_for()
    p.wait_for_function("() => !document.querySelector('[data-checking]')")
    assert len(reads)==2 and reads[-1] is None and not local.count(),reads
    assert b.rev()==rev+2 and len(calls)==1 and not errors,errors
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    print("PASS local offer on demand, lost response, no inference or new sample, no nudge after clear")


model.assistant_protocol = "mind-v1"
with tempfile.TemporaryDirectory() as folder:
    db = Path(folder)/"demo.sqlite"
    shutil.copyfile(ROOT/"weibu-v0.10.sqlite",db)
    out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
    out.mkdir(parents=True,exist_ok=True)
    init_db(db)
    init_queue(db)
    setup = GatewayBusiness(db)
    try:
        refs = seed(setup)
    finally:
        setup.c.close()
    server = make_server(db,model=model)
    server.config = {"endpoint":"https://fixture.invalid/v1/chat/completions","model":"synthetic"}
    b = GatewayBusiness(db)
    threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            try:
                run(server,b,out,page,refs)
            except Exception:
                page.screenshot(path=str(out/"interrupted.png"),animations="disabled")
                raise
            finally:
                browser.close()
    finally:
        b.c.close()
        server.shutdown()
        server.server_close()
