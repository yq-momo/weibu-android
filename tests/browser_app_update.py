"""Real local HTTP, disposable data, synthetic release transport and a fake Android handoff."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]
from app_update import FEED, PACKAGE, Updates, apk_url
from preview_fixtures import build_fixture
from release_info import VERSION_CODE
from server import make_server


class Result(io.BytesIO):
    status = 200


def exercise(browser, width, height, home):
    source = b"synthetic non-executable download" * 31000
    code = VERSION_CODE + 1
    record = {"schemaVersion":2, "applicationId":PACKAGE, "versionCode":code,
              "versionName":"0.3.0", "minSdk":24, "certificateSha256":"b" * 64,
              "apkSha256":hashlib.sha256(source).hexdigest(), "apkBytes":len(source),
              "notes":"让计划更容易调整。\n增加一周回顾，保留原有记录。",
              "downloadUrl":apk_url(code)}
    urls = []

    def fetch(url):
        urls.append(url)
        assert url in (FEED, record["downloadUrl"])
        return Result(json.dumps(record).encode() if url == FEED else source)

    db = home / "fiction.sqlite"
    build_fixture(db, "typical")
    updates = Updates(FEED, VERSION_CODE, "b" * 64, 35, home, home, fetch=fetch)
    server = make_server(db, release_channel=FEED, updates=updates)
    origin = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    ctx = browser.new_context(viewport=dict(width=width, height=height), is_mobile=True,
                              has_touch=True, locale="zh-CN", reduced_motion="reduce")
    ctx.add_init_script("window.WeibuUpdates = { installDownloaded: () => window.handOffs++ }; window.handOffs = 0;")
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort())
    errors = []
    page = ctx.new_page()
    page.set_default_timeout(12000)
    page.on("pageerror", lambda e: errors.append(str(e).replace(server.token, "[session]")))

    def snap(name):
        if "WEIBU_SCREENSHOTS" in os.environ:
            out = Path(os.environ["WEIBU_SCREENSHOTS"])
            out.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=str(out / f"{name}-{width}.png"), animations="disabled")

    def version():
        page.locator('[data-nav="growth"]').click()
        page.locator("#settings").click()
        page.locator('[data-set="version"]').click()
        expect(page.locator("#checkUpdate")).to_be_enabled()

    try:
        page.goto(origin + "/?session=" + server.token)
        page.locator("#viewUpdate").wait_for()
        assert urls == [FEED]
        snap("notification")
        page.locator("#viewUpdate").click()
        expect(page.locator("#newVersion")).to_have_text("新版本 0.3.0")
        expect(page.locator("#automaticUpdates")).to_be_checked()
        assert page.evaluate("window.handOffs") == 0
        assert page.locator(".update-panel").evaluate("e=>e.scrollWidth <= e.clientWidth + 1")
        snap("details")
        page.locator("#skipUpdate").click()
        expect(page.locator("#updateStatus")).to_contain_text("本版不再提醒")
        page.locator("#automaticUpdates").uncheck()
        expect(page.locator("#automaticUpdates")).to_be_enabled()
        page.reload()
        version()
        expect(page.locator("#automaticUpdates")).not_to_be_checked()
        assert urls == [FEED] and not page.locator("#viewUpdate").count()
        record["notes"] = "更新 <img src='unused' onerror='alert(1)'>"
        page.locator("#checkUpdate").click()
        expect(page.locator("#releaseNotes")).to_have_text(record["notes"])
        assert page.locator("#releaseNotes img").count() == 0
        record["notes"] = "准备安装，保留现有资料。"
        page.locator("#checkUpdate").click()
        expect(page.locator("#releaseNotes")).to_have_text(record["notes"])
        page.locator("#getUpdate").click()
        expect(page.locator("#getUpdate")).to_have_text("确认安装")
        assert updates.path.read_bytes() == source and page.evaluate("window.handOffs") == 0
        snap("ready")
        # Android 11 may kill the activity and the server while granting install permission.
        before = list(urls)
        server.updates = Updates(FEED, VERSION_CODE, "b" * 64, 35, home, home, fetch=fetch)
        page.reload()
        version()
        expect(page.locator("#getUpdate")).to_have_text("确认安装")
        assert urls == before and page.evaluate("window.handOffs") == 0
        snap("after-permission")
        page.locator("#getUpdate").click()
        assert page.evaluate("window.handOffs") == 1
        expect(page.locator("#checkUpdate")).to_be_enabled()
        record["certificateSha256"] = "c" * 64
        page.locator("#checkUpdate").click()
        expect(page.locator("#updateStatus")).to_contain_text("签名")
        expect(page.locator("#getUpdate")).to_be_hidden()
        assert not errors, errors
    finally:
        ctx.close()
        server.shutdown()
        server.server_close()
        thread.join(5)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or None)
        for width, height in ((320,640), (390,844)):
            with tempfile.TemporaryDirectory() as folder:
                exercise(browser, width, height, Path(folder))
        browser.close()
    print("PASS foreground event, quiet skip, persistent opt-out and manual check on both mobile widths")
    print("PASS plain text notes, verified bytes, explicit handoff and mismatched signer block")
