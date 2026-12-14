"""An estimate correction can suggest a reversible experiment, never silently apply one.

Runs on the real mobile web stack with a disposable database and a synthetic model.
"""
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
from mind_controls import save

calls=[]


def model(messages,tools):
    names={t["function"]["name"] for t in tools}
    command="apply_changes"
    if "finish_reflection" in names:
        command="finish_reflection"
        calls.append("week")
        data=json.loads(messages[-1]["content"])["activity"]
        assert data["estimateChanges"]["longer"]==2
        assert data["estimateAudit"]["matchesBeforeManual"]==2
        assert data["estimateAudit"]["different"]==1
        assert data["estimateHistory"]["restored"]==1
        obj={"reply":"两次录入后，你都把预计时间调长了。下次我可以多给一份留有余地的安排。"}
    elif messages[-1]["content"]=="这周我点选的试排后来怎样了？只核对。":
        calls.append("outcomes")
        data=json.loads(messages[1]["content"].split("\n",1)[1])["record"]["acceptedPlans"]
        assert data["placements"]==2 and data["moved"]==1 and data["checked"]==1
        obj={"commands":[],"reply":"两项里，勾选了一项，另一项改了日期。","reason":"只看采纳后实际的记录"}
    elif messages[-1]["content"]=="我今天误勾又撤销了，现在还算数吗？":
        calls.append("scoped")
        data=json.loads(messages[1]["content"].split("\n",1)[1])["record"]["periodSummary"]
        assert data["actionTitle"]=="核对装帧" and data["checks"]==data["undos"]==1 and data["kept"]==0
        obj={"commands":[],"reply":"","reason":"只查这条记录","showIds":[data["actionId"]]}
    elif messages[-1]["content"]=="这条估时调过几次？":
        calls.append("review")
        data=json.loads(messages[1]["content"].split("\n",1)[1])["record"]["adjustments"]
        assert data["title"]=="核对装帧" and len(data["rows"])==1
        obj={"commands":[],"reply":"手动改过一次，从十分钟调到二十分钟。","reason":"引用的待办"}
    elif messages[-1]["content"].startswith("帮我记一条"):
        calls.append("take")
        title=messages[-1]["content"].split("，")[1]
        obj={"commands":[{"type":"createItem","as":"t","payload":{"title":title}},
                         {"type":"decompose","payload":{"itemId":"t","actions":[{"title":title,"minutes":10}]}}],
             "reason":"按原话新增","mandate":"帮我记一条","reply":""}
    else:
        calls.append("preview")
        assert messages[-1]["content"]=="今天怎么排？先给方案。"
        obj={"commands":[],"suggestPlanId":"P1","reason":"给用户试排","reply":"先把两件保底安排好。"}
    return {"content":None,"tool_calls":[{"type":"function","id":"t","function":{
        "name":command,"arguments":json.dumps(obj,ensure_ascii=False)}}]}


def seed_history(db,b):
    # A live server starts its own queue worker. Do not let it race the
    # explicit step() calls that build this known historical state.
    from chat_queue import submit,step
    # A historical single-action capture predating the labelled estimate check.
    old={"commands":[{"type":"createItem","as":"x","payload":{"title":"送回样书"}},
              {"type":"decompose","payload":{"itemId":"x","actions":[{"title":"送回样书","minutes":25}]}}],
         "reason":"按原话新增","reply":"已记下"}
    submit(db,{"requestId":uid(),"text":"帮我记一下，送回样书，预计一刻钟。","refs":[]})
    assert step(db,lambda messages,tools:{"content":None,"tool_calls":[{"type":"function","id":"prior",
              "function":{"name":"apply_changes","arguments":json.dumps(old,ensure_ascii=False)}}]})
    prior=b.c.execute("SELECT id FROM actions WHERE title='送回样书'").fetchone()[0]
    for minutes in (10,25):
        b.command("editAction",{"actionId":prior,"minutes":minutes},uid(),b.rev())
    b.command("complete",{"actionId":prior},uid(),b.rev())
    for index,title in enumerate(("核对装帧","取回底片")):
        submit(db,{"requestId":uid(),"text":f"帮我记一条，{title}，预计10分钟",
                    "context":{"source":"business","page":"today"},"refs":[]})
        assert step(db,model)
        ident = b.c.execute("SELECT id FROM actions WHERE title=?",(title,)).fetchone()[0]
        b.command("editAction",{"actionId":ident,"minutes":20+5*index},uid(),b.rev())
        b.command("complete",{"actionId":ident},uid(),b.rev())
    for title in ("标出样书的勘误","填写借用清单","清点印泥"):
        item = b.command("createItem",{"title":title},uid(),b.rev())["itemId"]
        b.command("decompose",{"itemId":item,"actions":[{"title":title,"minutes":12}]},uid(),b.rev())
    save(b,{"kind":"day","value":{"day":b.today(),"floorCount":2,"capacityMinutes":40},
            "expectedRevision":b.rev(),"opId":uid()})


def check(server,b,out,p):
    errors=[]
    p.set_default_timeout(14000)
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.goto(f"http://127.0.0.1:{server.server_port}/?session="+server.token,wait_until="load")

    def shot(name,element):
        element.scroll_into_view_if_needed()
        assert p.evaluate("""() => [...document.querySelectorAll(
          '#messages,.msg,.mind-options,.mind-receipt,.mind-trial,.chat-sheet,.growth-pref'
        )].every(n=>n.clientWidth===0 || n.scrollWidth<=n.clientWidth+2)"""),name
        p.screenshot(path=str(out/(name+".png")),animations="disabled")

    p.click('[data-nav="growth"]')
    p.locator(".growth-understand-actions").wait_for()
    p.click("#collaborationReflection")
    trial=p.locator(".mind-start-trial")
    trial.wait_for()
    assert not b.projection()["preferences"]
    proof=p.locator("aside.mind-activity details").filter(has_text="项估时和原话不同")
    proof.locator("summary").tap()
    assert "送回样书" in proof.inner_text() and "你说 15 分钟，当时录入 25 分钟" in proof.inner_text()
    assert "仍有差异" in proof.inner_text() and "改回" not in proof.inner_text() and proof.inner_text().count("25 分钟")==1
    shot("numbers",proof)
    proof.locator("summary").tap()
    trail=p.locator("aside.mind-activity details").filter(has_text="估时修改经过")
    trail.locator("summary").tap()
    assert "1 项改回录入值" in trail.inner_text() and "25 → 10 → 25 分钟" in trail.inner_text()
    shot("history",trail)
    trail.locator("summary").tap()
    shot("invitation",trial)
    p.fill("#input","还在写")
    trial.tap()
    assert p.input_value("#input")=="还在写" and not b.pending_approvals()
    p.fill("#input","")
    trial.tap()
    review=p.locator(".approval-card")
    review.wait_for()
    assert "失效" in review.inner_text()
    assert not b.projection()["preferences"] and calls==["take","take","week"]
    p.wait_for_selector("#toast.on",state="hidden")
    p.wait_for_selector("[data-queue-status]",state="hidden")
    shown = review.locator(".approval-facts").inner_text()
    assert "月" in shown and "日" in shown and "+00:00" not in shown,shown
    shot("approval",review)
    p.get_by_text("确认全部",exact=True).click()
    p.get_by_text("限期记录",exact=False).wait_for()
    assert b.projection()["mind"]["trial"]
    assert not b.live(b.today())
    print("PASS read-only reflection, protect draft, user starts a separate approval, no immediate change")
    p.reload()
    p.click("#fab")
    p.fill("#input","今天怎么排？先给方案。")
    p.click("#send")
    light=p.locator(".mind-lighter")
    light.wait_for()
    assert not b.live(b.today()) and calls[-1]=="preview"
    group=p.locator(".mind-has-options").last
    assert "16 分钟" in group.inner_text()
    group.evaluate("node=>node.scrollIntoView({block:'center'})")
    shot("room",group)
    p.set_viewport_size({"width":320,"height":654})
    shot("room-small",light)
    light.tap()
    p.locator(".mind-lighter").wait_for(state="detached")
    p.get_by_text("按精简版安排，其余留在待安排。",exact=False).last.wait_for()
    assert len(b.live(b.today()))==2
    assert all(row["is_baseline"] for row in b.live(b.today()))
    assert calls==["take","take","week","preview"]
    print("PASS two floor groups kept, verified prefix only, no model for adoption")
    p.click("#closeChat")
    p.click('[data-nav="growth"]')
    p.click("#settings")
    p.click('[data-set="trial"]')
    stop=p.locator('#saveSetting')
    shot("stop",stop)
    stop.tap()
    p.locator('#saveSetting').wait_for(state="detached")
    assert not b.projection()["mind"].get("trial") and not b.projection()["preferences"]
    p.reload()
    p.click('[data-nav="growth"]')
    p.click("#settings")
    assert p.locator('[data-set="trial"]').count()==0
    assert not errors, errors
    assert len(b.live(b.today()))==2
    assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    print("PASS stopping early leaves work intact and persists after reload")
    p.reload()
    p.click("#fab")
    p.locator('.mind-requote[aria-label*="核对装帧"]').first.click()
    p.fill("#input","这条估时调过几次？")
    p.click("#send")
    evidence=p.locator("details.mind-trail")
    evidence.locator("summary").tap()
    assert "10 分钟 → 20 分钟" in evidence.inner_text() and "手动" in evidence.inner_text()
    assert "取回底片" not in evidence.inner_text()
    shot("trail",evidence)
    assert calls[-1]=="review" and not errors,errors
    print("PASS linked manual changes on selected task alone")
    target=b.c.execute("SELECT id FROM actions WHERE title='核对装帧'").fetchone()[0]
    b.command("undoComplete",{"actionId":target},uid(),b.rev())
    p.reload()
    p.click("#fab")
    p.locator('.mind-requote[aria-label*="核对装帧"]').first.click()
    p.fill("#input","我今天误勾又撤销了，现在还算数吗？")
    p.click("#send")
    scoped=p.locator("aside.mind-activity").filter(has_text="只看「核对装帧」")
    scoped.wait_for()
    assert scoped.locator("dd").all_inner_texts()==["1 次","1 次","0 次"]
    assert "那次勾选已撤销，不再计入完成数" in p.locator("#messages").inner_text()
    assert calls[-1]=="scoped" and not errors,errors
    shot("undo",scoped)
    print("PASS selected completion summary handles undo and prevents an empty card answer")
    import datetime as dt
    first,second=b.live(b.today())
    b.command("complete",{"actionId":b.unit(first["id"])["members"][0]["action_id"]},uid(),b.rev())
    b.command("moveUnit",{"unitId":second["id"],
        "day":str(dt.date.fromisoformat(b.today())+dt.timedelta(days=1))},uid(),b.rev())
    p.reload()
    p.click("#fab")
    p.fill("#input","这周我点选的试排后来怎样了？只核对。")
    p.click("#send")
    proof=p.locator("details.mind-follow-up").last
    proof.locator("summary").tap()
    assert "原安排下勾选 1 项" in proof.inner_text() and "改期 1 项" in proof.inner_text()
    assert "取回底片" not in proof.inner_text() and calls[-1]=="outcomes" and not errors,errors
    shot("accepted",proof)
    print("PASS visible plan choices linked to later checks and date changes")


model.assistant_protocol = "mind-v1"
with tempfile.TemporaryDirectory() as folder:
    db = Path(folder)/"demo.sqlite"
    shutil.copyfile(ROOT/"weibu-v0.10.sqlite",db)
    out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
    out.mkdir(parents=True,exist_ok=True)
    init_db(db)
    init_queue(db)
    initial = GatewayBusiness(db)
    try:
        seed_history(db,initial)
    finally:
        initial.c.close()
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
                print("calls",calls)
                print("UI state",page.evaluate("() => [typeof businessSnapshot==='undefined'?null:businessSnapshot?.revision,typeof chatReadOnly==='undefined'?null:chatReadOnly]"))
                print("stored",b.rev(),b.rows("SELECT json_extract(body,'$.trial.revision') version, json_extract(body,'$.trial.asOf') day FROM mind_receipts"))
                page.screenshot(path=str(out/"interrupted.png"),animations="disabled")
                raise
            finally:
                browser.close()
    finally:
        b.c.close()
        server.shutdown()
        server.server_close()
