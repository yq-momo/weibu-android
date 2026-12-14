"""Mobile end-to-end. The synthetic provider can suggest, never implement a tap."""
import datetime as dt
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
from gateway import GatewayBusiness
from server import make_server
from service import uid

seen = []


def model(messages,tools):
    seen.append(messages[-1]["content"])
    assert seen[-1]=="今天帮我试排一下，先给建议。",seen[-1]
    return {"content":None,"tool_calls":[{"type":"function","id":"preview","function":{
        "name":"apply_changes","arguments":json.dumps({"commands":[],"reason":"先预览","suggestPlanId":"P1",
        "reply":"展签今天就到期，咱们先处理它。","choices":["多余一","多余二"]},ensure_ascii=False)}}]}


def seed(b,subject,title,minutes,day=None,due=None):
    item = b.command("createItem",dict(title=subject,dueAt=due),uid(),b.rev())["itemId"]
    a = b.command("decompose",dict(itemId=item,actions=[dict(title=title,minutes=minutes)]),uid(),b.rev())["actionIds"][0]
    if day:
        b.command("schedule",dict(day=day,actionIds=[a],baseline=not b.live(day)),uid(),b.rev())
    return a


def check(server,b,out,p):
    today = b.today()
    tomorrow = str(dt.date.fromisoformat(today)+dt.timedelta(days=1))
    first = seed(b,"整理访谈","标记关键片段",30,today)
    second = seed(b,"照片备份","复制样片到硬盘",15,today)
    seed(b,"展签","校对开幕展签",25,due=today)
    later = seed(b,"档案","归还借阅卡",20)
    errors = []
    p.set_default_timeout(16000)
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")
    p.click("#fab")

    def ask(text):
        p.fill("#input",text)
        p.click("#send")

    def shot(name,element=None):
        if element is not None:
            element.scroll_into_view_if_needed()
        assert p.evaluate("""() => [...document.querySelectorAll(
          '#messages,.msg,.mind-options,.mind-receipt,.mind-pick-body,.chat-sheet'
        )].every(n=>n.clientWidth===0 || n.scrollWidth<=n.clientWidth+2)"""),name
        p.screenshot(path=str(out/(name+".png")),animations="disabled")

    def ordered(day):
        return [b.unit(u["id"])["members"][0]["action_id"] for u in b.live(day)]

    ask("把那个改到明天。")
    copy = p.locator(".mind-pick-body").filter(has_text="复制样片")
    copy.wait_for()
    assert not seen and ordered(today)==[first,second] and not ordered(tomorrow)
    assert "15 分钟" in copy.inner_text() and "明天" in copy.inner_text()
    shot("move",copy)
    p.fill("#input","我还在写别的")
    copy.tap()
    assert p.input_value("#input")=="我还在写别的"
    assert ordered(today)==[first,second] and len(b.rows("SELECT id FROM raw_inputs"))==1
    p.fill("#input","")
    copy.tap()
    p.locator(".mind-receipt-label").filter(has_text=tomorrow).last.wait_for()
    assert not seen and ordered(today)==[first] and ordered(tomorrow)==[second]
    assert p.input_value("#input")=="" and len(b.rows("SELECT id FROM raw_inputs"))==2
    assert p.locator(".mind-pick-body").count()==0
    shot("moved")
    print("PASS single tap, protect existing draft, preserve unselected row, no model calls")

    # Hold only the companion business read. A fresh suggestion can arrive
    # ahead of it. Never label it stale or offer a write on stale state.
    p.evaluate("""async () => {
      const adapter = window.weibuDataAdapter;
      const read = adapter.read.bind(adapter);
      const before = await read();
      adapter.read = async () => before;
      window.resumeBusiness = () => { adapter.read = read; };
    }""")
    ask("今天帮我试排一下，先给建议。")
    proposal = p.locator('[aria-label="试排建议"]').last
    proposal.wait_for()
    heading = p.locator("#chatThreads span")
    assert heading.inner_text()=="与微步聊聊"
    sizes = heading.evaluate("e => [e.clientWidth,e.scrollWidth]")
    pending = proposal.inner_text()
    print("Waiting on companion read", sizes, pending[-55:])
    shot("checking")
    assert "当时的试排" not in pending and "正在核对最新安排" in pending
    assert not proposal.locator(".mind-options,.mind-accept-draft").count()
    assert sizes[0]>=sizes[1]-1, sizes
    p.evaluate("() => window.resumeBusiness()")
    p.locator(".mind-swap").wait_for()
    assert len(seen)==1 and ordered(today)==[first]
    assert not p.get_by_text("多余一").count()
    card = p.locator(".mind-has-options").last
    assert card.locator(".plan-card-title").all_inner_texts()==["校对开幕展签","归还借阅卡"]
    shot("choices",card)
    p.set_viewport_size({"width":320,"height":720})
    shot("choices-320",card)
    p.locator(".mind-swap").tap()
    p.get_by_text("已对调前两项",exact=False).wait_for()
    p.locator(".mind-first").wait_for()
    assert len(seen)==1 and ordered(today)==[first]
    assert card.locator(".plan-card-title").all_inner_texts()==["归还借阅卡","校对开幕展签"]
    shot("swapped",card)
    p.locator(".mind-first").tap()
    p.get_by_text("只排了第一项",exact=False).wait_for()
    assert len(seen)==1 and ordered(today)==[first,later]
    assert p.locator(".mind-options").count()==0 and p.input_value("#input")==""
    shot("first")
    assert "尚未安排" not in p.locator('[aria-label="试排建议"]').last.inner_text()
    print("PASS swap is a preview, only-first applies the visible first action without inference at 320px")

    ask("今天帮我试排一下，先给建议。")
    p.locator(".mind-all").wait_for()
    assert p.locator(".mind-first,.mind-swap").count()==0
    p.locator(".mind-all").tap()
    p.get_by_text("已按试排的日期和顺序安排。",exact=False).wait_for()
    assert len(seen)==2 and len(ordered(today))==3
    assert not errors,errors
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    print("PASS one-button full adoption, delivery order, no extra helpers")


model.assistant_protocol = "mind-v1"
with tempfile.TemporaryDirectory() as folder:
    db = Path(folder)/"demo.sqlite"
    shutil.copyfile(ROOT/"weibu-v0.10.sqlite",db)
    out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
    out.mkdir(parents=True,exist_ok=True)
    server = make_server(db,model=model)
    server.config = {"endpoint":"https://fixture.invalid/v1/chat/completions","model":"synthetic"}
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
