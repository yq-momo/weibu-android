"""Direct Android updates. All network responses are synthetic and no APK is executed."""
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "modules")]
import app_update as up
from release_info import VERSION_CODE, VERSION_NAME
from server import make_server
from tools import release


class Response(io.BytesIO):
    status = 200


DATA = b"not an executable, only a delivery fixture" * 4000
PIN = "a" * 64


def offer(code=VERSION_CODE + 1, **overrides):
    return dict({"applicationId": up.PACKAGE, "schemaVersion": 2, "versionCode": code,
                 "versionName": "0.3.0", "notes": "合成更新说明", "apkBytes": len(DATA),
                 "downloadUrl": up.apk_url(code), "minSdk": 24, "certificateSha256": PIN,
                 "apkSha256": sha256(DATA).hexdigest()}, **overrides)


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now, self.calls = 10_000, []
        self.record = offer()
        self.payload = DATA
        self.client = self.create()

    def fetch(self, url):
        self.calls.append(url)
        if url == up.FEED:
            if isinstance(self.record, Exception):
                raise self.record
            return Response(encode(self.record))
        self.assertEqual(url, self.record["downloadUrl"])
        return Response(self.payload)

    def create(self):
        return up.Updates(up.FEED, VERSION_CODE, PIN, 30, self.root, self.root,
                          fetch=self.fetch, clock=lambda: self.now)

    def run_action(self, kind, **data):
        return self.client.action({"action":kind, **data})

    def test_foreground_throttle_persistence_explicit_optout_and_skip(self):
        code = VERSION_CODE + 1
        self.assertTrue(self.run_action("resume")["notify"])
        self.client = self.create()
        self.assertTrue(self.run_action("resume")["notify"])
        self.assertEqual(self.calls, [up.FEED])
        self.assertFalse(self.run_action("skip", code=code)["notify"])
        self.client = self.create()
        self.assertFalse(self.run_action("check")["notify"])
        self.now += up.INTERVAL
        self.record = offer(code + 1)
        self.assertTrue(self.run_action("resume")["notify"])
        self.run_action("automatic", enabled=False)
        self.client = self.create()
        self.now += 2 * up.INTERVAL
        self.assertFalse(self.run_action("resume")["notify"])
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.run_action("check")["status"], "available")
        self.assertEqual(len(self.calls), 4)

    def test_valid_long_utf8_notes_survive_a_restart_without_another_request(self):
        self.record = offer(notes="新" * 12000)
        self.assertEqual(self.run_action("resume")["notes"], self.record["notes"])
        self.client = self.create()
        self.assertEqual(self.run_action("resume")["notes"], self.record["notes"])
        self.assertEqual(self.calls, [up.FEED])

    def test_not_available_cannot_install_or_downgrade(self):
        for record, status in [
            (offer(VERSION_CODE), "current"), (offer(VERSION_CODE - 1), "channel_older"),
            (offer(minSdk=31), "unsupported"), (offer(certificateSha256="0" * 64), "different_signer"),
            ({"schemaVersion": 2, "paused": True, "applicationId": up.PACKAGE}, "paused"),
            (TimeoutError(), "error"), ({"schemaVersion": 2}, "error"),
        ]:
            self.record = record
            self.assertEqual(self.run_action("check")["status"], status)
            self.assertIsNone(self.client.install_info())
            with self.assertRaises(ValueError):
                self.run_action("download", code=VERSION_CODE + 1)
        self.assertTrue(all(p == up.FEED for p in self.calls))

    def test_bad_metadata_and_arbitrary_redirects_are_rejected(self):
        for changes in (dict(versionCode=True), dict(schemaVersion=2.0), dict(versionName="<bad>"),
                        dict(applicationId=up.PACKAGE + ".preview"), dict(minSdk=False), dict(apkBytes=0),
                        dict(apkBytes=up.APK_LIMIT + 1), dict(apkSha256="f"), dict(notes=""),
                        dict(notes="x" * 12001), dict(downloadUrl="https://example.invalid/x.apk"),
                        dict(downloadUrl=up.apk_url(99)), dict(extra="secret"), dict(notes="\x00")):
            with self.assertRaises(ValueError, msg=str(changes)[:40]):
                up.parse(encode(offer(**changes)))
        for raw in (b"[]" , b"{" + b"x" * up.MANIFEST_LIMIT,
                    b'{"schemaVersion":2,' + encode(offer())[1:]):
            with self.assertRaises(ValueError):
                up.parse(raw)
        tag = up.RELEASES + "/download/weibu-v9/weibu-update.json"
        asset = "https://release-assets.githubusercontent.com" + up.ASSET_DIR + "a-b?token=example"
        self.assertTrue(up._allowed_hop(up.FEED, tag))
        self.assertTrue(up._allowed_hop(tag, asset))
        for target in (asset.replace("https:", "http:"), asset.replace(".com/", ".com.bad/"),
                       asset.replace(".com/", ".com@other.test/"), asset.replace("1491026107", "5"),
                       tag + "?other", "https://127.0.0.1/", "file:///tmp/never"):
            self.assertFalse(up._allowed_hop(up.FEED, target))

    def test_no_partial_or_tampered_download_and_recheck_withdrawal(self):
        code = self.run_action("check")["versionCode"]
        for payload in (DATA[:-1], DATA + b"X", DATA[:-1] + b"X"):
            self.payload = payload
            self.assertFalse(self.run_action("download", code=code)["ready"])
            self.assertFalse(self.client.path.exists())
        self.payload = DATA
        self.assertTrue(self.run_action("download", code=code)["ready"])
        self.assertEqual(self.client.install_info()["apkSha256"], sha256(DATA).hexdigest())
        self.client.path.write_bytes(DATA[:-1] + b"X")
        self.assertIsNone(self.client.install_info())
        self.run_action("check")
        self.run_action("download", code=code)
        self.record = offer(code + 1)
        self.assertIsNone(self.client.install_info())
        self.assertFalse(self.client.state()["ready"])
        self.assertFalse(self.create().path.exists())

    def test_android_kill_on_install_permission_recovers_only_verified_downloads(self):
        code = self.run_action("resume")["versionCode"]
        self.assertTrue(self.run_action("download", code=code)["ready"])
        urls = list(self.calls)
        self.client = self.create()
        cached = self.run_action("resume")
        self.assertTrue(cached["ready"])
        self.assertEqual(cached["received"], len(DATA))
        self.assertEqual(self.calls, urls)
        self.assertEqual(self.client.install_info()["versionCode"], code)
        self.assertEqual(self.calls, urls + [up.FEED])
        self.client = self.create()
        self.record = {"schemaVersion":2, "applicationId":up.PACKAGE, "paused":True}
        self.assertIsNone(self.client.install_info())
        self.assertFalse(self.create().state()["ready"])
        self.assertFalse(self.client.path.exists())
        self.record = offer()
        self.run_action("check")
        for content in (None, DATA[:-1], DATA[:-1]+b"X"):
            self.run_action("download", code=code)
            if content is None:
                self.client.path.unlink()
            else:
                self.client.path.write_bytes(content)
            self.client = self.create()
            self.assertFalse(self.client.state()["ready"])
            self.assertIsNone(self.client.install_info())
            self.assertFalse(self.client.path.exists())
        self.run_action("download", code=code)
        updated = up.Updates(up.FEED, code, PIN, 30, self.root, self.root, fetch=self.fetch)
        self.assertFalse(updated.state()["ready"])
        self.assertFalse(updated.path.exists())

    def test_cancellation_concurrent_download_and_storage_failure(self):
        code = self.run_action("check")["versionCode"]
        started, resume = threading.Event(), threading.Event()

        class Paused(Response):
            def read(self, n):
                started.set()
                resume.wait(5)
                return super().read(n)

        self.client.fetch = lambda url: self.fetch(url) if url == up.FEED else Paused(DATA)
        operation = threading.Thread(target=self.run_action, args=("download",), kwargs={"code":code})
        operation.start()
        try:
            self.assertTrue(started.wait(5))
            self.assertEqual(self.run_action("download", code=code)["busy"], "download")
            self.run_action("cancel")
        finally:
            resume.set()
            operation.join(5)
        self.assertIn("取消", self.client.state()["message"])
        self.assertFalse(self.client.path.exists())
        with patch.object(up.shutil, "disk_usage") as disk:
            disk.return_value.free = 7
            self.assertIn("空间不足", self.run_action("download", code=code)["message"])

    def test_authenticated_loopback_only_and_cannot_set_network_target(self):
        path = self.root / "db.sqlite"
        shutil.copyfile(ROOT / "weibu-v0.10.sqlite", path)
        server = make_server(path, updates=self.client, release_channel=up.FEED)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/api/update"

        def call(data, auth):
            headers = {"Content-Type":"application/json"}
            if auth:
                headers["X-Weibu-Session"] = server.token
            with urllib.request.urlopen(urllib.request.Request(url, encode(data), headers), timeout=4) as r:
                return json.load(r)

        for data, auth, expected in [({"action":"resume"}, False, 403),
                                     ({"action":"check", "url":"https://example.test/"}, True, 400)]:
            with self.assertRaises(urllib.error.HTTPError) as raised:
                call(data, auth)
            self.assertEqual(raised.exception.code, expected)
        self.assertFalse(self.calls)
        self.assertEqual(call({"action":"resume"}, True)["status"], "available")
        self.assertEqual(self.calls, [up.FEED])
        request = up._request(up.FEED)
        self.assertIsNone(request.data)
        self.assertEqual(set(k.lower() for k, v in request.header_items()), {"user-agent","cache-control"})

    def test_public_files_use_verified_package_and_current_version(self):
        signed = self.root / "synthetic.apk"
        signed.write_bytes(DATA)
        info = dict(applicationId=up.PACKAGE, versionCode=VERSION_CODE, versionName=VERSION_NAME,
                    apk_sha256=sha256(DATA).hexdigest(), apk_bytes=len(DATA), source_sha="a" * 40)
        settings = {"previousCode":VERSION_CODE-1, "notes":"新功能", "certificate_sha256":PIN}
        draft = release.manifest(settings, up.FEED, info)
        self.assertEqual(draft["downloadUrl"], up.apk_url(VERSION_CODE))
        self.assertEqual(up.parse(encode(draft)), draft)
        with patch.object(release, "review", return_value=dict(info, manifest_draft=draft)):
            folder = self.root / "bundle"
            result = release.package(signed, "unused", settings, folder)
            self.assertFalse(result["published"])
            self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted(result["assets"]))
            self.assertEqual(up.parse((folder / "weibu-update.json").read_bytes()), draft)
            signed.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "changed"):
                release.package(signed, "unused", settings, self.root / "changed")
        self.assertEqual(json.loads((ROOT / "release-channel.json").read_text())["manifestUrl"], up.FEED)
        gradle = (ROOT / "android/app/build.gradle").read_text(encoding="utf-8")
        self.assertIn(f"versionCode {VERSION_CODE}\n", gradle)
        self.assertIn(f"versionName '{VERSION_NAME}'", gradle)
