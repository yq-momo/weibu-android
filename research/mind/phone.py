"""Run synthetic UI interactions through the phone layout, HTTP, worker and verified Luna.

No user-provided data, API keys, external browser URLs, production secrets or existing
database accepted. Deliberately outside the offline suite. Run with --luna and a new --out.
"""
import argparse
import base64
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from bench import HERE, state
from luna import Codex, Dialogue, EFFORT, MODEL
from vision import ImageReader, render


class OnlyScenario:
    assistant_protocol = "mind-v1"

    def __init__(self, host):
        self.host = host
        self.expected = self.photo = self.dialogue = self.excerpt = None
        self.calls = []

    def __call__(self, messages, tools):
        if self.photo:
            parts = messages[-1]["content"]
            if tools or len(messages)!=2 or parts[1]["image_url"]["url"] != self.photo:
                raise RuntimeError("Unexpected attachment")
            self.photo = None
            reader = ImageReader(self.host)
            result = reader.send(messages,tools)
            self.calls.append({"readImage":True,**reader.observed,"usage":reader.usage})
            return result
        # The business gateway inserts the reviewed excerpt before the record,
        # as its own untrusted message distinct from the user's request.
        if self.excerpt:
            reviewed = json.loads(messages[1]["content"].split("\n",1)[1])
            if reviewed!={"kind":"image","text":self.excerpt}:
                raise RuntimeError("No matching reviewed material")
        request = messages[3 if self.excerpt else 2]
        if not self.expected or request!={"role":"user","content":self.expected}:
            raise RuntimeError("No matching synthetic prompt")
        if not self.dialogue:
            self.dialogue = Dialogue(self.host,self.calls)
        return self.dialogue.request(messages,tools,90)

    def finish(self):
        if self.dialogue:
            self.dialogue.finish()
        self.dialogue = self.expected = None


def test_path(db,browser,server,b,lab,out,meta):
    from chat_queue import history
    base = "http://127.0.0.1:"+str(server.server_port)
    page = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror",lambda error:errors.append(error.name))
    page.goto(base+"/?session="+server.token,wait_until="load")
    path = out/"turns.jsonl"

    def shot(tag):
        page.screenshot(path=str(out/(tag+".png")),animations="disabled")
        assert not errors,errors
        assert not page.evaluate("""() => Array.from(document.querySelectorAll(
          '#app, .msg, .mind-receipt, #mindReview, .panelbody, #sheet .composer, .approval-card'
        )).some(e=>e.clientWidth>0 && e.scrollWidth>e.clientWidth+2)""")

    def send(tag,text,*,approve=False):
        before = state(b)
        start = len(lab.calls)
        n = len(history(db)["messages"])
        if text is not None:
            lab.expected = text
            page.fill("#input",text)
        else:
            text = page.input_value("#input")
        page.click("#send")
        page.wait_for_function("""(args) => args.approve ? !!document.querySelector('.approval-card')
                : document.querySelectorAll('[data-queue-reply]').length > args.n""",
                arg={"approve":approve,"n":n}, timeout=175000)
        lab.finish()
        if tag=="03-proposal":
            # The business read can complete just after the chat-history poll.
            page.locator(".mind-all").wait_for()
        shot(tag)
        saved = history(db)["messages"]
        assert len(saved)==n+1 and saved[-1]["text"]==text
        message = saved[-1]
        row = {"step":tag,"input":text,"reply":message["reply"],"status":message["status"],
               "approval":message["approval"],"receipt":message.get("receipt"),
               "calls":lab.calls[start:],"before":before,"after":state(b)}
        with path.open("a",encoding="utf-8") as f:
            print(json.dumps(row,ensure_ascii=False),file=f)
        print(tag,message["status"],len(row["calls"]),"calls",flush=True)
        assert message["hasReply"] and bool(row["approval"])==approve
        return row

    try:
        page.click("[data-mind-goal]")
        page.click("#floorPlus")
        page.fill("#mindMinutes","25")
        page.click("#saveSetting")
        page.locator("[data-mind-goal]").filter(has_text="25 分钟").wait_for()
        shot("00-target")
        page.click("#fab")
        saved = send("01-intake","帮我记两个独立待办。给旧书店发书单，15 分钟。给书架刷漆，40 分钟。先别排期。")
        first,second = sorted(saved["after"]["actions"],key=lambda a:a["estimated_minutes"])
        assert first["estimated_minutes"]==15 and "书单" in first["title"]
        assert second["estimated_minutes"]==40 and "漆" in second["title"]
        assert not saved["after"]["units"] and len(saved["after"]["items"])==2
        page.locator(".mind-receipt-row").filter(has_text="书单").locator(".mind-requote").click()
        edited = send("02-correction","刚才估少了，这条改成 20 分钟，别动其他的。")
        expected = edited["before"]
        next(a for a in expected["actions"] if a["id"]==first["id"])["estimated_minutes"]=20
        assert edited["after"]==expected
        page.click("#mindMore")
        page.click("#mindDiscuss")
        planned = send("03-proposal","今天只能拿出 25 分钟，按我的保底目标试排一下，给我看方案。")
        assert planned["before"]==planned["after"]
        page.locator(".mind-accept-draft").click()
        page.wait_for_function("() => !!document.querySelector('#refs').textContent.trim()")
        assert state(b)==planned["after"]
        shot("04-draft")
        adopted = send("05-saved",None)
        assert not adopted["calls"]
        plan, = b.live(b.today())
        assert plan["is_baseline"] and b.unit(plan["id"])["members"][0]["action_id"]==first["id"]
        assert not adopted["after"]["execution"]
        day = dt.date.fromisoformat(b.today())+dt.timedelta(days=2)
        notice = ("notice","合成活动确认","社区图书馆 · 夜读会",
                  f"{day:%Y 年 %m 月 %d 日}　19:00 — 20:30\n二楼小厅　已报名。请带上一本旧书。")
        image = render(browser,notice)
        (out/"06-notice.png").write_bytes(image)
        calls = len(lab.calls)
        page.set_input_files("#mindFile",dict(name="通知.png",mimeType="image/png",buffer=image))
        page.locator("#mindExtract").wait_for()
        assert len(lab.calls)==calls and "synthetic.invalid" in page.locator("#mindReview").inner_text()
        shot("07-consent")
        # The actual product strips camera metadata and re-encodes to JPEG.
        # Admit only the exact bytes shown in this synthetic consent preview.
        lab.photo = page.get_attribute("#mindReview .mind-preview","src")
        assert lab.photo.startswith("data:image/jpeg;base64,")
        sent = base64.b64decode(lab.photo.split(",",1)[1],validate=True)
        meta["previewHash"] = hashlib.sha256(sent).hexdigest()
        with page.expect_response(lambda r:r.url==base+"/api/material",timeout=165000) as extraction:
            page.click("#mindExtract")
        assert extraction.value.ok,extraction.value.status
        page.locator("#mindText").wait_for()
        assert len(lab.calls)==calls+1
        meta["vision"] = lab.calls[-1]
        meta["screenshotHash"] = hashlib.sha256(image).hexdigest()
        extracted = page.input_value("#mindText")
        assert all(s in extracted for s in ("夜读","二楼小厅","19:00","20:30"))
        shot("08-readback")
        lab.excerpt = extracted.replace("二楼小厅","三楼书房")
        page.fill("#mindText",lab.excerpt)
        page.click("#mindAttach")
        pending = send("09-preview","把截图里的夜读会加进日程，地点用我校对后的。",approve=True)
        assert pending["before"]==pending["after"] and not b.projection()["schedules"]
        assert "三楼书房" in page.locator(".approval-card").inner_text()
        page.get_by_text("确认全部",exact=True).click()
        page.locator(".mind-receipt .event-info").wait_for()
        shot("10-event")
        event, = state(b)["events"]
        assert event["starts_at"].startswith(f"{day}T19:00") and event["ends_at"].startswith(f"{day}T20:30")
        assert event["location"]=="三楼书房" and "夜读" in event["title"]
        assert not any("base64" in r["context_json"] for r in b.rows("SELECT context_json FROM chat_context"))
        page.reload()
        page.click("#fab")
        page.locator(".mind-receipt .event-info").filter(has_text="三楼书房").wait_for()
        shot("11-reopen")
        assert b.c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not b.c.execute("PRAGMA foreign_key_check").fetchall()
        assert len(history(db)["messages"])==5
        meta.update(final=state(b),passed=True)
        print("PASS real-model phone layout, adopted verbatim, corrected attachment, approval, reload")
    except Exception:
        page.screenshot(path=str(out/"interrupted.png"))
        raise
    finally:
        (out/"session.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--luna",action="store_true",required=True)
    parser.add_argument("--source",type=Path,default=HERE.parents[1])
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest, require_empty_seed
    from gateway import GatewayBusiness
    from server import make_server
    from playwright.sync_api import sync_playwright
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    if subprocess.check_output(["git","status","--porcelain"],cwd=root):
        raise RuntimeError("Select a clean candidate worktree")
    revision = subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    meta = {"commit":revision,"model":MODEL,"effort":EFFORT,"scenario":"bookstore","passed":False}
    args.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as folder, Codex() as host, sync_playwright() as pw:
        db = Path(folder)/"empty.sqlite"
        db.write_bytes(fixture)
        require_empty_seed(db)
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        lab = OnlyScenario(host)
        server = make_server(db,model=lab)
        server.config = dict(ImageReader.config)
        b = GatewayBusiness(db)
        threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
        try:
            test_path(db,browser,server,b,lab,args.out,meta)
        finally:
            browser.close()
            b.c.close()
            server.shutdown()
            server.server_close()


if __name__=="__main__":
    main()
