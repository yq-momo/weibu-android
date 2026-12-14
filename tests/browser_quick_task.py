"""Manual entry to completion, undo and delayed scheduling with an unconfigured empty install."""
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
    errors,writes = [],[]
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.set_default_timeout(11000)

    def lose(route):
        writes.append(route.request.post_data_json)
        if len(writes)==1:
            assert route.fetch().ok
            route.abort()
        else:
            route.continue_()
    p.route("**/api/mind-controls",lose)
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")

    def shot(name):
        overflow = p.evaluate("""() => [...document.querySelectorAll(
          'main,.mind-day,.mind-day-top,#sheet,.edit-body,.duration-options,.task-info'
        )].filter(el=>el.clientWidth && el.scrollWidth>el.clientWidth+2)
          .map(el=>[el.id || el.className || el.tagName,el.clientWidth,el.scrollWidth])""")
        assert not overflow, (name,overflow)
        p.screenshot(path=str(out/(name+".png")),animations="disabled")

    new = p.locator("[data-quick-task]")
    new.wait_for()
    shot("empty")
    new.tap()
    p.fill("#editTitle","取回雨伞")
    p.tap('[data-min="15"]')
    assert not p.is_visible("#editCriterion")
    assert p.locator("#saveEdit").inner_text()=="加入今天"
    shot("ready")
    p.tap(".mind-more-fields summary")
    p.fill("#editDue",b.today())
    p.fill("#editCriterion","拿到雨伞并检查伞骨")
    p.fill("#editNote","社区修理摊")
    p.tap("#saveEdit")
    check = p.locator("[data-check]")
    check.wait_for()
    assert len(writes)==1 and writes[0]["kind"]=="quickTask"
    item,=b.rows("SELECT id FROM items")
    action,=b.rows("SELECT id,title,estimated_minutes FROM actions")
    assert (action["title"],action["estimated_minutes"])==("取回雨伞",15)
    assert len(b.live(b.today()))==1
    p.locator(".task summary").tap()
    p.locator(".task [data-detail-edit]").tap()
    assert p.input_value("#editCriterion")=="拿到雨伞并检查伞骨" and p.input_value("#editNote")=="社区修理摊"
    assert p.input_value("#editDue")==b.today()
    assert b.state()["tasks"]==[] and b.state()["actions"][0]["standalone"]
    p.fill("#editDue","")
    p.fill("#editMin","12")
    p.tap("#saveEdit")
    p.locator("#editMin").wait_for(state="detached")
    assert b.one("actions",action["id"])["estimated_minutes"]==12
    assert b.state()["actions"][0]["actionDueAt"] is None
    p.reload()
    check.tap()
    p.locator('[data-check][aria-pressed=true]').wait_for()
    assert not b.next_decisions()["items"]
    p.reload()
    p.locator('[data-check][aria-pressed=true]').wait_for()
    check.tap()
    p.locator('[data-check][aria-pressed=false]').wait_for()
    assert [e["kind"] for e in b.rows("SELECT kind FROM execution_events ORDER BY rowid")]==["completed","undone"]
    print("PASS empty install with no model, lost response, edit, reload, complete, reopen and undo")
    p.wait_for_function("() => getComputedStyle(document.querySelector('#toast')).opacity === '0'")
    p.set_viewport_size({"width":320,"height":640})
    new.tap()
    p.fill("#editTitle","逐一核对展签")
    p.tap("#quickLater")
    assert p.locator("#saveEdit").inner_text()=="先记下"
    shot("later")
    p.tap("#saveEdit")
    p.locator("#editTitle").wait_for(state="detached")
    assert len(b.live(b.today()))==1 and len(writes)==2
    p.tap('[data-nav="plan"]')
    p.tap('[data-view="pool"]')
    start = p.locator("[data-start]")
    start.wait_for()
    assert start.count()==1
    # The tab moves 29px into the 18px gutter. Measure the settled layout,
    # without disabling movement or waiting for a particular width to pass.
    p.wait_for_function("() => !document.querySelector('.plan-content').getAnimations().length")
    shot("pool")
    start.tap()
    p.tap("#manualPlanSave")
    p.locator("#manualPlanSave").wait_for(state="detached")
    p.tap('[data-nav="today"]')
    p.locator("[data-check]").nth(1).wait_for()
    p.wait_for_function("() => getComputedStyle(document.querySelector('#toast')).opacity === '0'")
    shot("today")
    assert len(b.live(b.today()))==2
    new.tap()
    p.fill("#editTitle","这条不保存")
    p.tap("#cancel")
    p.locator("#editTitle").wait_for(state="detached")
    assert len(writes)==2 and not errors,errors
    assert len(b.rows("SELECT id FROM items"))==len(b.rows("SELECT id FROM actions"))==2
    assert b.c.execute("SELECT count(*) FROM ai_jobs").fetchone()[0]==0
    assert b.c.execute("SELECT count(*) FROM raw_inputs").fetchone()[0]==0
    assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    print("PASS unscheduled pool, choose a day, no extra write on cancel, no model jobs")

    tomorrow = str(dt.date.fromisoformat(b.today())+dt.timedelta(days=1))
    other = b.c.execute("SELECT id FROM actions WHERE id!=?",(action["id"],)).fetchone()[0]
    req = []
    def intercept(route):
        req.append(route.request.post_data_json)
        if len(req)==1:
            assert route.fetch().ok
            route.abort()
        else:
            route.continue_()
    p.route("**/api/command",intercept)

    def open_move():
        p.locator(".task summary").first.tap()
        p.locator("[data-reschedule]").first.tap()
        p.locator("#moveDate").wait_for()
    open_move()
    assert p.input_value("#moveDate")==tomorrow
    p.fill("#moveDate",b.today())
    assert p.is_disabled("#moveSave")
    p.tap(f'[data-move-day="{tomorrow}"]')
    shot("move")
    p.tap("#moveCancel")
    assert not req
    p.reload()
    open_move()
    p.tap("#moveSave")
    p.locator("#moveSave").wait_for(state="detached")
    assert len(req)==1 and req[0]["type"]=="moveUnit"
    assert len(b.live(b.today()))==1 and len(b.live(tomorrow))==1
    assert b.unit(b.live(tomorrow)[0]["id"])["members"][0]["action_id"]==action["id"]
    p.reload()
    open_move()
    p.tap('[data-move-day=""]')
    p.tap("#moveSave")
    p.locator("#moveSave").wait_for(state="detached")
    assert req[-1]["type"]=="unschedule"
    assert not b.live(b.today()) and len(b.live(tomorrow))==1
    assert b.state()["readyActionIds"]==[other]
    p.tap('[data-nav="plan"]')
    p.tap('[data-view="pool"]')
    p.locator(".pool summary").first.tap()
    p.locator(".pool [data-detail-edit]").tap()
    p.fill("#editNote","临时文字")
    p.tap(".remove-one")
    assert p.locator("#editWarning").is_visible() and not p.locator("#removeOne").count()
    p.fill("#editNote","")
    p.tap(".remove-one")
    p.tap("#keepOne")
    assert len(req)==2 and b.state()["readyActionIds"]==[other]
    p.reload()
    p.tap('[data-nav="plan"]')
    p.tap('[data-view="pool"]')
    p.locator(".pool summary").first.tap()
    p.locator(".pool [data-detail-edit]").tap()
    p.tap(".remove-one")
    p.tap("#removeOne")
    p.locator("#removeOne").wait_for(state="detached")
    assert len(req)==3 and req[-1]["type"]=="deleteAction"
    assert not b.state()["readyActionIds"] and b.one("actions",other)["status"]=="deleted"
    assert b.one("actions",action["id"])["status"]=="pending" and len(b.live(tomorrow))==1
    print("PASS move pending action once after lost reply, return to pool, cancel and confirm scoped removal")

    def cmd(name,**args):
        return b.command(name,args,uid(),b.rev())
    i = cmd("createItem",title="两联单")["itemId"]
    group = cmd("decompose",itemId=i,actions=[{"title":"核对甲联"},{"title":"复印乙联"}])["actionIds"]
    cmd("schedule",actionIds=group,day=b.today(),baseline=True)
    p.reload()
    p.tap('[data-nav="today"]')
    open_move()
    assert p.locator(".move-day li").count()==2
    shot("whole-group")
    # Another writer completes one member while the date sheet is open.
    cmd("complete",actionId=group[1])
    p.tap("#moveSave")
    p.locator("#moveError").wait_for()
    assert len(b.live(b.today()))==1 and len(b.live(tomorrow))==1
    p.reload()
    p.tap('[data-nav="today"]')
    p.locator(".task summary").first.tap()
    assert not p.locator("[data-reschedule]").count()
    assert not b.c.execute("SELECT * FROM ai_jobs").fetchall()
    assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
    assert not errors,errors
    print("PASS whole-group preview, prevent stale move and preserve started units without model calls")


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
