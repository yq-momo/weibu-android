"""Mobile UI using loopback HTTP, a synthetic provider, and a disposable v0.10 seed."""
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

calls = []
today = ""


def model(messages, tools):
    calls.append((list(messages),tools))
    if not tools:
        return {"content":"4 月 10 日晚 7 点，地点待核对。"}
    text = messages[-1]["content"]
    if "finish_reflection" in {t["function"]["name"] for t in tools}:
        edits = json.loads(text)["activity"]["estimateChanges"]
        assert any(e["atEntry"]=="向两家店询问空档" and e["original"]==15 and e["adjusted"]==25
                   for e in edits["examples"])
        return {"content":None,"tool_calls":[{"id":"self","type":"function","function":{
            "name":"finish_reflection","arguments":json.dumps({"reply":"给两家店留的时间从 15 分钟改到了 25 分钟。"})}}]}
    response = {"commands":[],"reason":"合成测试","reply":"先确认一下。"}
    if messages[-1]["role"]=="tool" and messages[-2]["tool_calls"][0]["function"]["name"]=="preview_days":
        plan = json.loads(text)
        response.update(suggestPlanId=plan["planId"],reply="先要样稿，后天再核对地址。")
    elif text.startswith("大后天14点到15点我有空"):
        rec = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
        assert rec["window"]["continuousMinutes"]==20
        response.update(suggestPlanId=rec["optionalPlan"]["planId"],reply="中间有课，把两件事分开放。")
    elif text=="明天和后天怎么排？":
        assert "preview_days" in [t["function"]["name"] for t in tools]
        days = [{"day":str(dt.date.fromisoformat(today)+dt.timedelta(days=i)),
                 "availableMinutes":m} for i,m in [(1,10),(2,5)]]
        return {"content":None,"tool_calls":[{"id":"several","type":"function","function":{
            "name":"preview_days","arguments":json.dumps({"days":days})}}]}
    elif text=="今天退回了什么？":
        record = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
        assert record["planChanges"]["steps"][0]["nameAtChange"]=="核对两个地址"
        response.update(reply="退回过核对地址，之后重新排到了后天。")
    elif text=="那条问清数量，估时改成十分钟":
        record = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
        if record.get("references"):
            r, = record["references"]
            response.update(mandate=text,reply="按这条来。",commands=[
                {"type":"editAction","payload":{"actionId":r["id"],"minutes":10}}])
        else:
            response.update(reply="哪一条？")
    elif text=="调研的第一步":
        record = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
        method = next(m for g in record["personalMethods"] for m in g["methods"] if m["scope"]=="调研")
        response.update(mandate=text,reply="",commands=[
            {"type":"createItem","as":"topic","payload":{"title":"调研小店寄售意愿"}},
            {"type":"decompose","payload":{"itemId":"topic","actions":[{"title":"找一家拒绝寄售的小店"}],
               "methodRefs":[{"id":method["id"],"version":method["version"]}]}}])
    elif text=="这周记住排练室先签到":
        response.update(mandate=text,reply="到期后不再作为当前规则。",commands=[{"type":"setKnowledge","payload":{
            "content":"先到前台签到","scope":"排练室","kind":"context","validUntil":expiry}}])
    elif text=="我该怎么开头":
        response.update(reply="给最近见过的一位店主发个简短的询问。可以只问是否愿意接收本地作者的单张样品，不必在第一条信息里列全套合作细节。发出就可以把这一步勾掉。如果对方有兴趣，再把对话带回来，一起判断需要准备哪些材料和信息。正文中的 <img src=x> 只是一段原始文字。")
    elif text=="试排一下":
        record = json.loads(messages[1]["content"].split("\n",1)[1])["record"]
        assert record["readOnly"]
        response.update(suggestPlanId=record["optionalPlan"]["planId"],reply="留五分钟核实地点，今天就不再加别的了。")
    elif text.startswith("把引用的 "):
        assert text.endswith("重新看看，先不安排。")
        response.update(reply="知道了，这份试排先留着。")
    elif text=="今天有效几次？":
        response.update(reply="今天还没有勾选记录。")
    elif text=="选哪种":
        response.update(choices=["只留一个想法","拆成可做的一步","<b>不处理</b>"])
    elif text=="只讨论":
        response.update(commands=[{"type":"createItem","as":"i","payload":{"title":"不得出现"}}],
                        mandate=text)
    elif text=="记一件事":
        response.update(reply="先从收集意见开始。",mandate=text,commands=[
            {"type":"createItem","as":"i","payload":{"title":"办一场摄影展"}},
            {"type":"decompose","as":"a","payload":{"itemId":"i","actions":[
                {"title":"向两家店询问空档","minutes":15,"completionCriterion":"拿到可选时段"}]}},
            {"type":"schedule","payload":{"actionIds":["a:0"],"day":today}}])
    elif text=="加到日程":
        assert any("二楼小厅" in m["content"] for m in messages)
        response.update(reply="请确认是否将这场夜读会加入日程。",mandate=text,commands=[{
            "type":"createCalendar","payload":{"title":"夜读会","startsAt":today+"T19:00:00+08:00",
            "endsAt":today+"T20:30:00+08:00","timezone":"Asia/Shanghai","location":"二楼小厅","note":"带上样书"}}])
    return {"content":None,"tool_calls":[{"id":"choice","type":"function","function":{
        "name":"apply_changes","arguments":json.dumps(response,ensure_ascii=False)}}]}


model.assistant_protocol = "mind-v1"
with tempfile.TemporaryDirectory() as folder:
    db = Path(folder)/"demo.sqlite"
    shutil.copyfile(ROOT/"weibu-v0.10.sqlite",db)
    out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
    out.mkdir(parents=True,exist_ok=True)
    server = make_server(db,model=model)
    server.config = {"endpoint":"https://fixture.invalid/v1/chat/completions","model":"synthetic"}
    b = GatewayBusiness(db)
    today = b.today()
    expiry = str(dt.date.fromisoformat(today)+dt.timedelta(days=4))+"T00:00:00+08:00"
    threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            p = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            p.set_default_timeout(12500)
            errors = []
            p.on("pageerror",lambda e:errors.append(str(e)))
            start = "http://127.0.0.1:"+str(server.server_port)
            p.goto(start+"/?session="+server.token,wait_until="load")

            def shot(name):
                too_wide = p.evaluate("""() => Array.from(document.querySelectorAll(
                 '#app, .sheet, .msg, .mind-receipt, .mind-stepper, #mindReview, .panelbody, #sheet .composer'
                )).filter(e=>e.clientWidth>0 && e.scrollWidth>e.clientWidth+2).map(e=>e.className||e.id)""")
                assert not too_wide,too_wide
                return p.screenshot(path=str(out/(name+".png")),animations="disabled")

            p.click("[data-mind-goal]")
            p.click("#floorPlus")
            p.fill("#mindMinutes","1441")
            assert p.is_disabled("#saveSetting")
            p.fill("#mindMinutes","20")
            p.keyboard.press("Escape")
            assert p.locator("#floorValue").inner_text()=="1 组"
            shot("day-target")
            p.click("#saveSetting")
            p.locator("[data-mind-goal]").filter(has_text="20 分钟").wait_for()
            assert b.projection()["mind"]["days"][0]["floorCount"]==1
            p.click("[data-mind-help]")
            assert "先给建议" in p.input_value("#input")
            assert p.locator("#mindRead").count()
            p.fill("#input","")
            p.click("#closeChat")
            p.click('[data-nav="growth"]')
            p.click("#settings")
            p.click('[data-set="assistant"]')
            assert p.get_attribute('[data-value="adaptive"]',"aria-pressed")=="true"
            examples=set()
            for voice in ("natural","detail","warm","brief"):
                p.click('[data-pref="voice"][data-value="'+voice+'"]')
                examples.add(p.locator("#voiceExample").inner_text())
                assert p.get_attribute('[data-value="adaptive"]',"aria-pressed")=="true"
                if voice=="warm":
                    p.set_viewport_size({"width":320,"height":640})
                    p.wait_for_selector("#toast.on",state="hidden")
                    shot("voice-warm")
                    p.set_viewport_size({"width":390,"height":844})
            assert len(examples)==4 and not calls
            shot("preferences")
            p.click("#saveSetting")
            p.locator("#saveSetting").wait_for(state="detached")
            assert b.projection()["mind"]["assistant"]["voice"]=="brief"
            p.click('[data-nav="today"]')
            p.click("#fab")
            # A manually cleared message can still carry the quoted day.
            # Do not silently drop read-only mode when reopening that draft.
            assert p.locator("#mindRead").is_visible()
            p.click("#mindRead")
            assert not p.locator("#mindRead").count()
            print("PASS daily floor and capacity work before first task, guarded editing and conversational settings persist")

            p.click("#mindMore")
            p.click("#mindDiscuss")
            p.fill("#input","只讨论")
            p.click("#send")
            p.locator(".mind-zero").first.wait_for()
            assert not b.rows("SELECT id FROM items")
            p.fill("#input","选哪种")
            p.click("#send")
            p.locator(".mind-choices button").first.wait_for()
            assert not p.locator(".mind-choices b").count()
            p.locator(".mind-choices button").first.click()
            assert p.input_value("#input")=="只留一个想法"
            assert len(b.rows("SELECT id FROM raw_inputs"))==2
            shot("choices")
            p.fill("#input","记一件事")
            p.click("#send")
            p.locator(".mind-receipt .plan-card-title").first.wait_for()
            p.locator(".mind-requote").first.wait_for()
            assert "拿到可选时段" in p.locator(".mind-receipt").inner_text()
            assert "保底" in p.locator(".mind-receipt").inner_text()
            p.locator(".mind-requote").first.click()
            assert p.locator("#refs").get_by_text("向两家店询问空档").count()==1
            p.click("#refs [data-remove]")
            p.click("#closeChat")
            p.locator("[data-check]").first.wait_for()
            image = shot("today-with-goal")
            p.click("#fab")
            p.locator(".mind-receipt").first.wait_for()
            shot("action-receipt")
            print("PASS discuss cannot write, choices are safe drafts, a saved action uses the real card and can be quoted")

            def upload(name,mime,data):
                p.set_input_files("#mindFile",dict(name=name,mimeType=mime,buffer=data))

            p.set_viewport_size(dict(width=320,height=640))
            p.click("#mindMore")
            with p.expect_file_chooser() as picker:
                p.click("#mindChoose")
            picker.value.set_files(dict(name="摘录.txt",mimeType="text/plain",buffer="一段虚构摘录".encode()))
            p.locator("#mindText").wait_for()
            assert p.input_value("#mindText")=="一段虚构摘录"
            p.click("#mindCancel")
            assert not p.locator("#mindExcerpt").count()
            before = len(calls)
            upload("测试照片.png","image/png",image)
            p.locator("#mindExtract").wait_for()
            assert "fixture.invalid" in p.locator("#mindReview").inner_text()
            assert len(calls)==before
            shot("attachment-recipient")
            p.click("#mindExtract")
            p.locator("#mindText").wait_for()
            assert len(calls)==before+1 and not calls[-1][1]
            assert all("向两家店" not in str(m) for m in calls[-1][0])
            p.fill("#mindText","夜读会 19:00–20:30，二楼小厅，带上样书")
            shot("attachment-edit")
            p.click("#mindAttach")
            assert p.locator("#mindExcerpt").count()
            assert "提案" in p.input_value("#input")
            p.click("#mindMore")
            p.click("#mindDiscuss")
            assert "提炼" in p.input_value("#input")
            p.fill("#input","保留这句手写内容")
            p.click("#mindRead")
            assert p.input_value("#input")=="保留这句手写内容"
            p.click("#closeChat")
            p.click("#fab")
            p.click("#mindExcerpt")
            assert "二楼小厅" in p.input_value("#mindText")
            p.click("#mindAttach")
            p.fill("#input","加到日程")
            p.click("#send")
            p.get_by_text("确认全部",exact=True).wait_for()
            assert b.projection()["schedules"]==[]
            assert "二楼小厅" in p.locator(".approval-card").inner_text()
            facts = p.locator(".approval-card .approval-facts").inner_text()
            assert "19:00–20:30 UTC+08:00" in facts and "T19:" not in facts
            assert "T19:00:00+08:00" in p.locator(".approval-card").text_content()
            assert p.evaluate("proposalInterval('2031-03-28T23:10:12+01:00','2031-03-29T04:05:00+02:00')") == (
                "2031-03-28 23:10:12 UTC+01:00–2031-03-29 04:05 UTC+02:00")
            shot("approval")
            p.get_by_text("确认全部",exact=True).click()
            p.locator(".mind-receipt .event-info").wait_for()
            assert b.projection()["schedules"][0]["location"]=="二楼小厅"
            p.locator(".mind-receipt .event-info").scroll_into_view_if_needed()
            p.locator(".mind-receipt .event-detail p").filter(has_text="带上样书").wait_for(state="visible")
            prior = p.locator(".mind-receipt details").filter(has_text="确认前的说明")
            assert "请确认是否" in prior.text_content() and not prior.evaluate("e=>e.open")
            assert "请确认是否" not in p.locator("#messages").inner_text()
            shot("calendar-receipt")
            assert "二楼小厅" in p.locator(".mind-receipt .event-info").inner_text()
            assert len(b.rows("SELECT id FROM raw_inputs"))==4
            assert not any("base64" in r["context_json"] for r in b.rows("SELECT context_json FROM chat_context"))
            assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert not b.rows("PRAGMA foreign_key_check")
            assert not errors,errors
            print("PASS mobile file picker, recipient confirmation, local edit, reopen, whole approval and calendar readback")
            p.click("#closeChat")
            i = b.command("createItem",{"title":"看场地"},uid(),b.rev())["itemId"]
            a = b.command("decompose",{"itemId":i,"actions":[{"title":"核对两个地址","minutes":5}]},
                          uid(),b.rev())["actionIds"][0]
            p.click("#fab")
            p.click("#mindMore")
            p.click("#mindDiscuss")
            p.fill("#input","试排一下")
            p.click("#send")
            p.locator(".mind-accept-draft").wait_for()
            assert len(b.live(today))==1
            assert "建议进阶" in p.locator('[aria-label="试排建议"]').inner_text()
            shot("suggestion")
            p.locator(".mind-accept-draft").click()
            p.wait_for_function("() => document.querySelector('#input').value.includes('把引用的 ')")
            assert p.locator("#refs").get_by_text("核对两个地址").count()==1
            assert len(b.live(today))==1
            assert len(b.rows("SELECT id FROM raw_inputs"))==5
            before = len(calls)
            p.click("#send")
            p.get_by_text("已按试排的日期和顺序安排。",exact=False).wait_for()
            assert len(calls)==before
            assert len(b.live(today))==2
            assert b.unit(b.live(today)[1]["id"])["members"][0]["action_id"]==a
            p.click("#closeChat")
            p.click('[data-nav="growth"]')
            p.locator(".reflection-page .review-choices").wait_for()
            p.click('[data-review-kind="period"]')
            p.fill("#input","今天有效几次？")
            p.click("#send")
            p.locator(".mind-activity").wait_for()
            assert p.locator(".mind-activity dd").all_inner_texts()==["0 次"]*3
            shot("review")
            assert not errors,errors
            print("PASS a read-only suggestion becomes a quoted draft, only next send schedules, period evidence is visible")
            p.click("#closeChat")
            p.click('[data-nav="today"]')
            p.set_viewport_size({"width":390,"height":575})
            p.locator(".task-info details > summary").first.click()
            p.wait_for_function("""() => ['[data-detail-edit]','[data-mind-progress]'].every(sel=>{
                const el=document.querySelector(sel), b=el.getBoundingClientRect();
                const hit=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
                return b.height>0 && b.bottom<=document.querySelector('main').getBoundingClientRect().bottom
                  && (el===hit || el.contains(hit));
            })""",timeout=2500)
            shot("revealed")
            p.locator("[data-mind-progress]").first.click()
            p.set_viewport_size({"width":390,"height":844})
            p.fill("#progressText","初选场地只剩周四 <试排>")
            assert p.is_enabled("#saveSetting")
            shot("progress")
            p.keyboard.press("Escape")
            assert p.locator("#progressText").count()
            p.click("#saveSetting")
            p.locator("#progressText").wait_for(state="detached")
            check = b.rows("SELECT id,progress FROM items WHERE progress IS NOT NULL")
            assert len(check)==1 and check[0]["progress"]=="初选场地只剩周四 <试排>"
            assert not b.rows("SELECT id FROM personal_knowledge")
            p.locator(".task-info details > summary").first.click()
            assert p.get_by_text("初选场地只剩周四 <试排>",exact=False).first.is_visible()
            p.locator("[data-mind-progress]").first.click()
            p.fill("#progressText","")
            assert "清除" in p.locator("#progressCount").inner_text()
            p.click("#saveSetting")
            p.locator("#progressText").wait_for(state="detached")
            assert not b.rows("SELECT id FROM items WHERE progress IS NOT NULL")
            assert not errors,errors
            print("PASS progress can be recorded, inspected and cleared without completing an action or creating knowledge")
            p.click("[data-mind-goal]")
            p.fill("#mindMinutes","15")
            p.click("#saveSetting")
            p.locator("[data-mind-help]").filter(has_text="超出 5 分钟").wait_for()
            p.click("[data-mind-help]")
            assert "核对两个地址" in p.locator(".mind-back-row").inner_text()
            assert len(b.live(today))==2
            p.click("#mindDiscussDay")
            assert p.locator("#mindRead").count()
            p.click("#send")
            relief = p.locator(".mind-relief")
            relief.wait_for()
            assert "核对两个地址" in relief.inner_text() and "20 分钟减到 15 分钟" in relief.inner_text()
            assert len(b.live(today))==2
            shot("relief")
            relief.locator(".mind-accept-draft").click()
            p.wait_for_function("() => document.querySelector('#input').value.includes('退回待安排')")
            assert "核对两个地址" in p.locator("#refs").inner_text()
            assert len(b.live(today))==2
            before = len(calls)
            p.click("#send")
            p.get_by_text("已退回待安排，行动还在。",exact=False).wait_for()
            assert len(calls)==before
            remaining = b.live(today)
            assert len(remaining)==1 and remaining[0]["is_baseline"]==1
            assert b.one("actions",a)["status"]=="pending"
            assert not errors,errors
            print("PASS capacity reduction stays read-only until an explicit quoted send, keeping the baseline and action")
            p.click("#closeChat")
            p.click('[data-nav="growth"]')
            p.click("#settings")
            p.click('[data-set="assistant"]')
            p.click('[data-value="detail"]')
            assert p.is_disabled("#mindStudy")
            p.click('[data-value="brief"]')
            revision = b.rev()
            model_calls = len(calls)
            p.click("#mindStudy")
            p.locator(".study-option").first.click()
            shot("preference-embedded")
            p.click(".study-skip")
            p.click("#close")
            p.click("#settings")
            p.click('[data-set="assistant"]')
            p.evaluate("() => window.WeibuFiles = {saveFeedback(name, value){window.fileOut={name,value}}}")
            p.click("#mindStudy")
            assert "2 /" in p.locator(".study-count").inner_text()
            p.click(".study-none")
            p.click(".study-overview")
            p.click(".study-primary")
            sample = p.evaluate("() => window.fileOut")
            assert sample["name"].endswith(".json")
            answers = json.loads(sample["value"])
            assert [r["status"] for r in answers["questions"][:3]]==["skipped","none","unanswered"]
            assert p.is_disabled(".study-primary")
            p.evaluate("() => window.weibuFeedbackExportResult('已取消')")
            assert p.is_enabled(".study-primary")
            assert len(calls)==model_calls and b.rev()==revision
            assert b.projection()["mind"]["assistant"]["voice"]=="brief"
            assert not errors,errors
            print("PASS preference study reuses native file handoff, never calls a model and never changes settings or work")
            extra = b.command("createItem",{"title":"印请柬"},uid(),b.rev())["itemId"]
            b.command("decompose",{"itemId":extra,"actions":[{"title":"请店家发样稿","minutes":10}]},
                      uid(),b.rev())
            p.reload()
            p.click("#fab")
            tomorrow,after = [str(dt.date.fromisoformat(today)+dt.timedelta(days=d)) for d in (1,2)]
            for changed in (True,False):
                p.click("#mindMore")
                p.click("#mindDiscuss")
                p.fill("#input","明天和后天怎么排？")
                p.click("#send")
                heading = p.locator(".mind-receipt-header").filter(has_text="多日试排")
                p.wait_for_function("(n)=>Array.from(document.querySelectorAll('.mind-receipt-header')).filter(e=>e.textContent.includes('多日试排')).length===n",arg=1 if changed else 2)
                section = heading.last.locator("..")
                for date in [tomorrow,after]:
                    assert date+" · 建议保底" in section.inner_text()
                assert not b.live(tomorrow) and not b.live(after)
                if changed:
                    section.scroll_into_view_if_needed()
                    shot("horizon")
                section.locator(".mind-accept-draft").click()
                p.wait_for_function("() => document.querySelector('#input').value.includes('多日建议')")
                draft = p.input_value("#input")
                before = len(calls)
                if changed:
                    p.fill("#input",draft+"重新看看，先不安排。")
                    p.click("#send")
                    p.get_by_text("知道了，这份试排先留着。",exact=False).wait_for()
                    assert len(calls)==before+1 and not b.live(tomorrow) and not b.live(after)
                else:
                    p.click("#closeChat")
                    p.click("#fab")
                    assert p.input_value("#input")==draft
                    p.click("#send")
                    p.wait_for_function("()=>Array.from(document.querySelectorAll('.msg.assistant')).filter(x=>x.textContent.includes('已按试排的日期和顺序安排。')).length===2")
                    assert len(calls)==before
                    assert len(b.live(tomorrow))==len(b.live(after))==1
                    assert b.unit(b.live(after)[0]["id"])["members"][0]["action_id"]==a
                    shot("horizon-saved")
            assert not errors,errors
            print("PASS cross-day plans are visible, edited drafts go to the model, unchanged drafts survive reopening and schedule locally")
            def ask(utterance):
                p.fill("#input",utterance)
                p.click("#send")

            ask("今天退回了什么？")
            p.locator(".mind-adjustments").wait_for()
            assert "核对两个地址" in p.locator(".mind-adjustments").inner_text()
            shot("adjustments")
            ask("我该怎么开头")
            detail = p.locator("details.mind-more-text")
            detail.wait_for()
            assert "可以只问" not in detail.inner_text()
            detail.locator("summary").click()
            p.get_by_text("收起补充内容",exact=True).wait_for()
            assert "可以只问" in detail.inner_text() and not detail.locator("img").count()
            shot("brief")
            p.click("#closeChat")
            names = {}
            for title in ["试吃","团购"]:
                n = b.command("createItem",{"title":title},uid(),b.rev())["itemId"]
                names[title] = b.command("decompose",{"itemId":n,"actions":[{"title":"问清数量","minutes":30}]},
                                         uid(),b.rev())["actionIds"][0]
            b.command("setMethod",{"scope":"调研","key":"起手","content":"先找一个反例"},uid(),b.rev())
            p.reload()
            p.click("#fab")
            demand = "那条问清数量，估时改成十分钟"
            ask(demand)
            pick = p.get_by_role("button",name="选这条 团购")
            pick.wait_for()
            assert all(b.one("actions",i)["estimated_minutes"]==30 for i in names.values())
            shot("choose-one")
            pick.click()
            assert p.input_value("#input")==demand and "团购" in p.locator("#refs").inner_text()
            assert all(b.one("actions",i)["estimated_minutes"]==30 for i in names.values())
            p.click("#send")
            p.get_by_text("按这条来。",exact=False).wait_for()
            assert [b.one("actions",i)["estimated_minutes"] for i in names.values()]==[30,10]
            p.locator(".message-quote").filter(has_text="团购 · 问清数量").last.wait_for()
            shot("chosen")
            saved = p.locator(".mind-receipt").last.inner_text()
            assert "团购" in saved and "试吃" not in saved,saved
            print("PASS returned action history, expandable plain text, and two identically named actions resolved via quoted draft")
            ask("调研的第一步")
            methods = p.locator(".mind-methods")
            methods.locator("summary").click()
            assert "先找一个反例" in methods.inner_text() and "第 1 版" in methods.inner_text()
            p.wait_for_function("""() => document.querySelector('.mind-methods').getBoundingClientRect().bottom <=
                document.querySelector('#messages').getBoundingClientRect().bottom+1""")
            shot("method")
            ask("这周记住排练室先签到")
            p.locator(".approval-card").wait_for()
            assert "排练室" in p.locator(".approval-card").inner_text()
            assert "失效" in p.locator(".approval-card").inner_text()
            assert len(b.projection()["preferences"])==1
            shot("memory-approval")
            p.get_by_text("确认全部",exact=True).click()
            p.get_by_text("限期记录",exact=False).wait_for()
            p.click("#closeChat")
            p.click('[data-nav="growth"]')
            p.click('[data-growth-panel="understand"] > summary')
            record = p.locator(".growth-pref").filter(has_text="先到前台签到")
            record.scroll_into_view_if_needed()
            end = dt.datetime.fromisoformat(expiry)
            stamp = f"{end.year}年{end.month}月{end.day}日 00:00"
            assert all(x in record.inner_text() for x in ["你已确认","排练室","失效时间 "+stamp]), record.inner_text()
            shot("knowledge")
            record.locator("[data-correct-pref]").click()
            assert "先到前台签到" in p.locator("#refs").inner_text() and "纠正" in p.input_value("#input")
            assert not errors,errors
            print("PASS cited method version, temporary memory approval, origin, expiry, and linked correction")
            date = str(dt.date.fromisoformat(today)+dt.timedelta(days=3))
            b.command("createCalendar",dict(title="网课",startsAt=date+"T14:20:00+08:00",
                endsAt=date+"T14:40:00+08:00",timezone="Asia/Shanghai"),uid(),b.rev())
            owner = b.command("createItem",{"title":"核查订货"},uid(),b.rev())["itemId"]
            steps = b.command("decompose",dict(itemId=owner,actions=[
                dict(title="打印货单",minutes=15),dict(title="抄写日期",minutes=20)]),uid(),b.rev())
            p.reload()
            p.click("#fab")
            p.click("#mindMore")
            p.click("#mindDiscuss")
            ask("大后天14点到15点我有空，试排一下打印货单和抄写日期。")
            p.locator(".mind-clock").last.wait_for()
            window = p.locator(".mind-receipt").filter(has=p.locator(".mind-clock"))
            assert window.count()==1 and len(window.locator(".mind-clock").all_inner_texts())==2
            assert "采纳时只排到这一天" in window.inner_text() and not b.live(date)
            shot("window")
            window.locator(".mind-accept-draft").click()
            p.wait_for_function("() => document.querySelector('#input').value.includes('时刻仅供参考')")
            before = len(calls)
            p.click("#send")
            p.get_by_text("按天保存，未新建日程",exact=False).wait_for()
            assert len(calls)==before and len(b.live(date))==2
            assert set(steps["actionIds"])=={b.unit(u["id"])["members"][0]["action_id"] for u in b.live(date)}
            assert len([e for e in b.projection()["schedules"] if e["title"]=="网课"])==1
            shot("window-saved")
            assert not errors,errors
            print("PASS free spans are examples, adoption schedules on the right day without duplicating events")
            p.click("#closeChat")
            original = b.c.execute("SELECT id FROM actions WHERE title='向两家店询问空档'").fetchone()[0]
            for minutes in (20,25):
                b.command("editAction",{"actionId":original,"minutes":minutes},uid(),b.rev())
            p.reload()
            p.click('[data-nav="growth"]')
            p.locator(".growth-understand-actions").wait_for()
            p.click("#collaborationReflection")
            evidence = p.locator(".mind-activity details").filter(has_text="录入后手动调整的估时")
            evidence.locator("summary").wait_for()
            assert evidence.count()==1
            assert p.locator(".mind-activity details.mind-follow-up").count()==1
            evidence.locator("summary").click()
            assert "向两家店询问空档 · 15 → 25 分钟" in evidence.inner_text()
            assert "无法据此判断实际用时" in evidence.inner_text()
            # A forced redraw used to detach every message, losing open details and focus.
            assert evidence.evaluate("""node => {
                const heading=node.querySelector("summary");
                heading.focus();
                window.WeibuQueueUI.draw(true);
                const ids=[...document.querySelectorAll("[data-queue-reply]")].map(n=>n.dataset.queueReply);
                return node.isConnected && node.open && document.activeElement===heading && ids.length===new Set(ids).size;
            }""")
            p.set_viewport_size({"width":320,"height":695})
            evidence.scroll_into_view_if_needed()
            shot("estimate-review")
            p.reload()
            p.click("#fab")
            evidence.locator("summary").click()
            assert "向两家店询问空档 · 15 → 25 分钟" in evidence.inner_text()
            assert not errors,errors
            print("PASS weekly estimate details are readable at 320px and preserved on reload")
            browser.close()
    finally:
        b.c.close()
        server.shutdown()
        server.server_close()
