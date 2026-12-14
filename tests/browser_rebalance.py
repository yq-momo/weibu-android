"""Touch the real estimate editor and local conditional plan, without a provider."""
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
from server import Handler, make_server
from service import uid
from mind_controls import save


class DropSavedReply(Handler):
    """Exercise the actual WebView recovery path without forwarding a second POST."""
    def reply(self, status, body):
        if self.path == "/api/mind-controls" and status == 200:
            self.server.dropped.append((body["opId"],body["revision"]))
            self.close_connection = True
            return
        super().reply(status,body)


def check(page,b,demo,out):
    def group(name,cost,*,base=False,due=None,more=None):
        item = b.command("createItem",{"title":name,"dueAt":due},uid(),b.rev())["itemId"]
        actions = [{"title":name,"minutes":cost}]
        if more:
            actions.append({"title":more,"minutes":5})
        steps = b.command("decompose",{"itemId":item,"actions":actions},uid(),b.rev())["actionIds"]
        unit = b.command("schedule",{"day":b.today(),"actionIds":steps,"baseline":base},uid(),b.rev())["unitId"]
        return unit,steps

    def shot(name):
        assert page.evaluate("""() => [...document.querySelectorAll(
           '.mind-balance,.mind-day,.sheet,.panelbody,.panel-actions,.mind-keep,.mind-back-row,button'
        )].every(e=>!e.clientWidth || e.scrollWidth<=e.clientWidth+2)"""),name
        page.screenshot(path=str(out/(name+".png")),animations="disabled")

    first,_ = group("交出展览手册",30,base=True,due=b.today())
    second,_ = group("取样书",10,more="核对装订")
    third,steps = group("挑选扉页用纸",10)
    save(b,{"opId":uid(),"expectedRevision":b.rev(),"kind":"day",
            "value":{"day":b.today(),"capacityMinutes":55,"floorCount":1}})
    errors,writes = [],[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("request",lambda r:writes.append(r.url.rsplit("/",1)[-1]) if r.method=="POST" else None)
    page.set_default_timeout(15000)
    page.goto(f"http://127.0.0.1:{demo.server_port}/?session="+demo.token)
    notice = page.locator("[data-mind-help]")
    page.locator("[data-mind-goal]").wait_for()
    assert not notice.count()
    page.locator('[data-edit="'+steps[0]+'"]').first.dblclick()
    page.fill("#editMin","20")
    page.click("#saveEdit")
    notice.filter(has_text="超出 10 分钟").wait_for()
    page.wait_for_selector("#toast.on",state="hidden")
    shot("notice")
    rev = b.rev()
    notice.tap()
    preview = page.locator("#mindVariant")
    assert "65 → 50 分钟" in preview.inner_text()
    assert "取样书、核对装订" in page.locator(".mind-back-row").inner_text()
    assert not page.locator(".mind-risk").count()
    shot("proposed")
    page.locator("[data-stay]").tap()
    assert "挑选扉页用纸" in page.locator(".mind-back-row").inner_text()
    assert "65 → 45 分钟" in preview.inner_text()
    shot("pinned")
    page.set_viewport_size({"width":320,"height":665})
    page.locator("[data-stay]").tap()
    assert "截止" in page.locator(".mind-risk").inner_text()
    assert "保底" in page.locator(".mind-risk").inner_text()
    assert not page.locator("[data-stay]").count()
    shot("risk")
    page.locator("#mindUnpin").tap()
    assert "65 → 50 分钟" in preview.inner_text()
    page.locator("#back").tap()
    assert len(b.live(b.today()))==3 and b.rev()==rev
    notice.tap()
    page.locator("[data-stay]").tap()
    assert not any(name=="mind-controls" or "chat-submit" in name for name in writes)
    # The application sends one real request. The test server closes its socket
    # after commit. Require the app to read back that exact operation's receipt.
    assert "65 → 45 分钟" in preview.inner_text()
    with page.expect_response(lambda r: "/api/command-status?opId=" in r.url) as receipt:
        page.locator("#saveSetting").tap()
    assert len(demo.dropped)==1, demo.dropped
    op,version = demo.dropped[0]
    response = receipt.value
    assert response.ok and response.url.endswith("?opId="+op) and version==rev+1
    assert response.json()["committed"] is True
    notice.wait_for(state="detached")
    assert preview.count()==0
    page.reload()
    page.locator("[data-mind-goal]").wait_for()
    assert len(b.live(b.today()))==2 and b.rev()==rev+1
    assert [u["id"] for u in b.live(b.today())]==[first,second]
    assert b.unit(third)["status"]=="returned" and b.one("actions",steps[0])["status"]=="pending"
    assert not b.rows("SELECT * FROM ai_jobs") and not b.rows("SELECT * FROM personal_knowledge")
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
    assert not errors and writes.count("mind-controls")==1,(writes,errors)
    shot("resolved")
    print("PASS offline edit, indivisible group, pin, risk, reset, close, apply once after lost reply, reload")


with tempfile.TemporaryDirectory() as folder:
    db = Path(folder)/"over.sqlite"
    shutil.copyfile(ROOT/"weibu-v0.10.sqlite",db)
    out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
    out.mkdir(parents=True,exist_ok=True)
    server = make_server(db,model=None)
    server.dropped = []
    server.RequestHandlerClass = DropSavedReply
    b = GatewayBusiness(db)
    threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            try:
                check(page,b,server,out)
            except Exception:
                page.screenshot(path=str(out/"interrupted.png"),animations="disabled")
                raise
            finally:
                browser.close()
    finally:
        b.c.close()
        server.shutdown()
        server.server_close()
