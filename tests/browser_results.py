"""Check a final step, voluntarily record a partial result, ask, then undo."""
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
    data = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
    facts = data["resultCheck"]
    calls.append(facts)
    assert facts["progress"]=="青禾店周六只能借一台。"
    assert facts["order"]=="先勾选行动，后更新事项进展"
    return {"content":"青禾店只借到一台，还差一台。可以问问附近的放映室有没有空闲设备。"}


def seed(b):
    def add(name,**p):
        return b.command(name,p,uid(),b.rev())

    item = add("createItem",title="社区放映会",outcome="借到两台投影仪")["itemId"]
    actions = add("decompose",itemId=item,actions=[
        dict(title="向青禾店确认周六可借的数量",minutes=10,completionCriterion="收到店里的答复"),
        dict(title="核对放映室的电源接口",minutes=5)])["actionIds"]
    simple = add("createItem",title="取票")["itemId"]
    plain = add("decompose",itemId=simple,actions=[dict(title="取车票",minutes=5)])["actionIds"][0]
    for i,a in enumerate(actions+[plain]):
        add("schedule",actionIds=[a],day=b.today(),baseline=i==0)
    return item,*actions,plain


def run(server,b,out,p,refs):
    item,focus,other,simple = refs
    errors = []
    p.set_default_timeout(14000)
    p.on("pageerror",lambda error:errors.append(str(error)))
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")

    def shot(name):
        assert p.evaluate("""() => [...document.querySelectorAll(
          '#messages,.msg,.mind-progress-goal,.task-info,.sheet,.mind-result,.mind-report'
        )].every(n=>n.clientWidth===0 || n.scrollWidth<=n.clientWidth+2)"""),name
        p.screenshot(path=str(out/(name+".png")),animations="disabled")

    def toggle(action,done=True):
        selector=f'[data-check="{action}"]'
        p.locator(selector).tap()
        p.locator(selector+'[aria-pressed="'+str(done).lower()+'"]').wait_for()

    toggle(simple)
    assert not p.locator(".mind-report").count()
    toggle(other)
    assert not p.locator(".mind-report").count()
    toggle(focus)
    button = p.locator(".mind-report")
    button.wait_for()
    assert not calls and button.count()==1 and not b.one("items",item)["progress"]
    assert b.one("items",item)["status"]=="active"
    shot("checked")
    p.set_viewport_size({"width":320,"height":640})
    button.tap()
    assert p.locator(".mind-progress-goal").inner_text()=="目标是借到两台投影仪"
    p.fill("#progressText","青禾店周六只能借一台。")
    shot("partial")
    p.click("#saveSetting")
    p.locator("#progressText").wait_for(state="detached")
    assert not calls and b.one("items",item)["progress"]=="青禾店周六只能借一台。"
    assert b.one("items",item)["status"]=="active" and not b.projection()["preferences"]
    p.reload()
    p.locator(f'[data-check="{focus}"][aria-pressed="true"]').wait_for()
    assert not button.count()
    p.locator("#fab").press("Shift+Enter")
    p.locator(".task.selectable-ref").filter(has_text="向青禾店").tap()
    p.tap("#fab")
    p.fill("#input","这件事的目标达成了吗？接下来可以怎么做？先不改。")
    p.tap("#send")
    proof=p.locator(".mind-result")
    proof.locator("summary").tap()
    proof.scroll_into_view_if_needed()
    assert "手动勾选行动" in proof.inner_text() and "手动更新事项进展" in proof.inner_text()
    assert len(calls)==1
    shot("proof-small")
    p.set_viewport_size({"width":390,"height":844})
    proof.scroll_into_view_if_needed()
    shot("proof")
    p.click("#closeChat")
    toggle(focus,False)
    assert not button.count()
    assert b.one("items",item)["progress"]=="青禾店周六只能借一台。"
    assert b.one("actions",focus)["status"]=="pending"
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not errors,errors
    print("PASS optional result, correction, lasting progress, no automatic model calls, historical evidence")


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
