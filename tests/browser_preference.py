"""Exercise the actual single-file survey as a local attachment on narrow phone screens."""
import json
import os
from pathlib import Path
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from research.mind.preferences import load, render


def check(p):
    assert p.evaluate("""() => Array.from(document.querySelectorAll(
        'body, .study, .study-scroll, .study-option, .study-record, .study-foot, .study-jump'
    )).every(e=>e.scrollWidth<=e.clientWidth+2)""")
    assert p.locator(".study-foot").is_visible()
    assert p.locator(".study-foot").bounding_box()["y"]>0
    assert p.evaluate("""() => Array.from(document.querySelectorAll('.study button'))
        .filter(b=>b.clientHeight>0).every(b=>b.getBoundingClientRect().height>=44)""")


def run():
    data = load()
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        tmp = Path(folder)
        out = Path(os.environ.get("WEIBU_SCREENSHOTS",folder))
        out.mkdir(parents=True,exist_ok=True)
        local = tmp/"微步 偏好.html"
        local.write_text(render(),encoding="utf8")
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        p = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        p.set_default_timeout(6500)
        network,errors = [],[]
        p.on("request",lambda r:network.append(r.url) if r.url.startswith(("http:","https:")) else None)
        p.on("pageerror",lambda e:errors.append(str(e)))

        def shot(label):
            check(p)
            p.screenshot(path=str(out/(label+".png")),animations="disabled")

        p.goto(local.as_uri())
        p.wait_for_selector('[data-answer="A"]')
        assert p.locator(".study-primary").is_disabled()
        shot("welcome")
        p.click('[data-answer="A"]')
        p.click('[data-answer="B"]')
        assert p.locator('.study-option[aria-pressed="true"]').count()==2
        p.click(".study-note-button")
        comment = '卡片可以少一句话 <img src=x onerror=alert(1)>'
        p.fill(".study-note",comment)
        order = p.locator(".study-option").all_inner_texts()
        p.reload()
        assert p.locator(".study-option").all_inner_texts()==order
        assert p.input_value(".study-note")==comment
        assert p.locator('.study-option[aria-pressed="true"]').count()==2
        p.click(".study-primary")
        p.click('[data-answer="B"]')
        p.click(".study-none")
        assert not p.locator('.study-option[aria-pressed="true"]').count()
        p.click(".study-primary")
        p.click(".study-skip")
        assert p.locator('h2').inner_text()==data["scenes"][3]["title"]
        p.click('[data-answer="A"]')
        p.click(".study-overview")
        shot("summary")
        p.locator(".study-jump").first.click()
        assert p.input_value(".study-note")==comment
        p.click(".study-primary")
        assert p.locator('.study-jump').count()==len(data["scenes"])
        with p.expect_download() as event:
            p.click(".study-primary")
        event.value.save_as(tmp/"feedback.json")
        received = json.loads((tmp/"feedback.json").read_text(encoding="utf8"))
        rows = received["questions"]
        assert received["format"]=="weibu.preference.v1" and received["edition"]==data["edition"]
        assert [r["status"] for r in rows[:5]]==["accepted","none","skipped","accepted","unanswered"]
        assert received["summary"]=={"answered":3,"total":len(rows),"accepted":2,"none":1,"skipped":1,
                                     "multiple":1,"unanswered":len(rows)-4}
        assert rows[0]["note"]==comment and len(rows[0]["accepted"])==2
        assert rows[3]["accepted"]==[rows[3]["options"][0]["id"]]
        for i, q in enumerate(rows):
            assert sorted(x["id"] for x in q["options"])==sorted(x["id"] for x in data["scenes"][i]["options"])
        assert not network and not errors,(network,errors)
        print("PASS offline preference page keeps display order and multi-selection, distinguishes none/skip/unanswered, exports JSON without network")

        p.set_viewport_size({"width":320,"height":640})
        p.click(".study-clear")
        p.click(".study-cancel")
        assert "3 题" in p.locator("h2").inner_text()
        p.click(".study-clear")
        p.click(".study-erase")
        for i,s in enumerate(data["scenes"]):
            assert p.locator("h2").inner_text()==s["title"]
            assert p.locator(".study-option").count()==len(s["options"])
            assert not p.locator('[aria-pressed="true"]').count() and p.input_value(".study-note")==""
            check(p)
            if i==1:
                p.click('[data-answer="B"]')
                shot("small-choice")
            p.click(".study-skip")
        assert "答了 0 题" in p.locator("h2").inner_text()
        check(p)
        p.add_init_script("""Object.defineProperty(window,'localStorage',{get(){throw Error('storage disabled')}});
              Object.defineProperty(navigator,'clipboard',{value:undefined});""")
        p.reload()
        assert "无法保存" in p.locator(".study-local").inner_text()
        p.locator(".study-option").last.click()
        p.click(".study-overview")
        p.click(".study-copy-json")
        assert p.locator(".study-note").is_visible()
        assert json.loads(p.input_value(".study-note"))["summary"]["answered"]==1
        assert not network and not errors,(network,errors)
        print("PASS reset requires confirmation, all scenarios fit 320px and blocked storage and clipboard remain usable")
        browser.close()


if __name__=="__main__":
    run()
