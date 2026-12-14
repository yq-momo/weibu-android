"""The direct Android distribution channel. No model, database, or remote URL from the UI."""
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
from urllib.parse import urljoin, urlsplit
import urllib.request


PACKAGE = "com.weibu.local"
RELEASES = "https://github.com/yq-momo/weibu-android/releases"
FEED = RELEASES + "/latest/download/weibu-update.json"
ASSET_DIR = "/github-production-release-asset/1491026107/"
MANIFEST_LIMIT = 64 * 1024
APK_LIMIT = 256 * 1024 * 1024
INTERVAL = 6 * 60 * 60
NETWORK_ERRORS = (ValueError, OSError, http.client.HTTPException, UnicodeError, RecursionError)


def apk_url(code):
    return f"{RELEASES}/download/weibu-v{code}/weibu-{code}.apk"


def _require(condition):
    if not condition:
        raise ValueError("Invalid update")


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs))
    return obj


def parse(raw):
    """The release builder and installed app consume exactly the same contract."""
    _require(0 < len(raw) <= MANIFEST_LIMIT)
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    _require(isinstance(data, dict) and data.get("applicationId") == PACKAGE
             and type(data.get("schemaVersion")) is int and data["schemaVersion"] == 2)
    if data.get("paused") is True and set(data) == {"schemaVersion", "applicationId", "paused"}:
        return data
    _require(set(data) == {"schemaVersion", "applicationId", "versionCode", "versionName", "notes",
                           "downloadUrl", "apkBytes", "apkSha256", "certificateSha256", "minSdk"})
    code, name, notes = data["versionCode"], data["versionName"], data["notes"]
    _require(type(code) is int and 0 < code <= 2_100_000_000
             and type(data["apkBytes"]) is int and 0 < data["apkBytes"] <= APK_LIMIT
             and type(data["minSdk"]) is int and 24 <= data["minSdk"] <= 100
             and isinstance(name, str) and re.fullmatch("[A-Za-z0-9._-]{1,64}", name)
             and isinstance(notes, str) and notes.strip() and len(notes) <= 12000
             and not any(ord(c) < 32 and c not in "\n\r\t" for c in notes)
             and data["downloadUrl"] == apk_url(code)
             and _digest(data["apkSha256"]) and _digest(data["certificateSha256"]))
    notes.encode("utf-8")  # Reject lone JSON surrogates before writing a local HTTP response.
    return data


def _allowed_hop(source, target):
    if not target.isascii() or len(target) > 8192 or "\\" in target or any(ord(c) <= 32 for c in target):
        return False
    if source == FEED and re.fullmatch(re.escape(RELEASES) + r"/download/weibu-v[1-9][0-9]*/weibu-update\.json", target):
        return True
    parsed = urlsplit(target)
    return (source.startswith(RELEASES + "/") and parsed.scheme == "https"
            and parsed.netloc == "release-assets.githubusercontent.com"
            and not parsed.fragment and parsed.path.startswith(ASSET_DIR)
            and re.fullmatch(r"[a-zA-Z0-9_-]+", parsed.path[len(ASSET_DIR):]) is not None)


class _ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        _require(_allowed_hop(req.full_url, target))
        return _request(target)


def _request(url):
    return urllib.request.Request(url, headers={"User-Agent":"Weibu-Update/2", "Cache-Control":"no-cache"})


def _open(url):
    # No session cookies, Content-Type from local HTTP, model endpoint or credentials.
    return urllib.request.build_opener(_ReleaseRedirect()).open(_request(url), timeout=12)


def _hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _prefs(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (type(data.get("auto")) is bool and type(data.get("next")) is int
                and type(data.get("skip")) is int):
            return data
    except (OSError, ValueError, AttributeError, RecursionError):
        pass
    # A damaged opt-out must not silently turn networking back on.
    return {"auto":not path.exists(), "next":0, "skip":0}


class Updates:
    """One operation at a time. Status reads and cancellation never wait for a download."""

    def __init__(self, channel, code, certificate, sdk, home, cache, *, fetch=_open, clock=time.time):
        _require(channel == FEED and _digest(certificate))
        self.code, self.certificate, self.sdk = code, certificate, sdk
        self.file = Path(home) / "update-settings.json"
        self.path = Path(cache) / "weibu-update.apk"
        self.fetch, self.clock = fetch, clock
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.prefs = _prefs(self.file)
        self.offer = None
        self.result = {"status":"idle", "message":"可随时手动检查新版。"}
        self.busy = ""
        self.received = 0
        self.ready = False
        try:
            # Keep the same UTF-8 budget as the public feed after a restart.
            saved = parse(json.dumps(self.prefs.get("offer"), ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8"))
            if (not saved.get("paused") and saved["versionCode"] > code
                    and saved["certificateSha256"] == certificate and saved["minSdk"] <= sdk):
                self.offer = saved
                self.result = {"status":"available", "message":"上次检查发现新版，下载前将重新核实。"}
        except NETWORK_ERRORS:
            pass
        # Android can kill this process when the user grants installation permission.
        # Recover a completed download only. Never initiate installation on startup.
        if (self.offer and self.prefs.get("downloaded") == self.offer["apkSha256"]
                and self._matches(self.offer)):
            self.ready = True
            self.received = self.offer["apkBytes"]
            self.result["message"] = "已重新核对下载文件，确认安装时将复查发布状态。"
        try:
            if not self.ready:
                self.path.unlink(missing_ok=True)
            for folder in self.path.parent.glob("weibu-download-*"):
                part = folder / "update.part"
                if folder.is_dir() and not folder.is_symlink():
                    part.unlink(missing_ok=True)
                    folder.rmdir()
        except OSError:
            pass

    def _matches(self, offer):
        try:
            return (not self.path.is_symlink() and self.path.is_file()
                    and self.path.stat().st_size == offer["apkBytes"]
                    and _hash(self.path) == offer["apkSha256"])
        except OSError:
            return False

    def _save(self, **changes):
        prefs = {**self.prefs, **changes}
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(prefs, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.file)
        self.prefs = prefs

    def state(self):
        offer, prefs = self.offer, self.prefs
        result = dict(self.result, automatic=prefs["auto"], busy=self.busy,
                      received=self.received, ready=self.ready)
        if offer:
            result.update({key:offer[key] for key in ("versionCode","versionName","notes","apkBytes")})
            result["notify"] = prefs["auto"] and prefs["skip"] != offer["versionCode"]
        return result

    def _read(self):
        with closing(self.fetch(FEED)) as response:
            _require(response.status == 200)
            return parse(response.read(MANIFEST_LIMIT + 1))

    def _check(self):
        self.busy = "check"
        try:
            m = self._read()
            if m.get("paused"):
                status, message = "paused", "发布者已暂停更新，可继续使用当前版本。"
            elif m["versionCode"] < self.code:
                status, message = "channel_older", "已安装的版本更新，无需降级。"
            elif m["versionCode"] == self.code:
                status, message = "current", "你正在使用最新版本。"
            elif m["certificateSha256"] != self.certificate:
                status, message = "different_signer", "新版签名与当前安装不一致。请保留原应用和数据，联系发布者。"
            elif m["minSdk"] > self.sdk:
                status, message = "unsupported", "新版需要更高的 Android 版本，当前版本仍可使用。"
            else:
                status, message = "available", "有新版本可用。"
            offer = m if status == "available" else None
            if self.offer != offer:
                self.ready = False
                self.received = 0
            self.offer = offer
            self.result = {"status":status, "message":message}
            self._save(next=int(self.clock()) + INTERVAL, offer=offer,
                       downloaded=offer["apkSha256"] if offer and self.ready else None)
        except NETWORK_ERRORS:
            self.offer, self.ready = None, False
            self.result = {"status":"error", "message":"暂时无法核实新版本。请稍后重试，原有记录不受影响。"}
            try:
                self._save(next=int(self.clock()) + 3600, offer=None, downloaded=None)
            except OSError:
                pass

    def _download(self):
        self.busy, self.received, self.ready = "download", 0, False
        self.cancel.clear()
        info = self.offer
        size = info["apkBytes"]
        try:
            self.path.unlink(missing_ok=True)
            if shutil.disk_usage(self.path.parent).free < 2 * size + 16 * 1024 * 1024:
                self.result["message"] = "可用空间不足。请腾出空间后重试，勿清除微步数据。"
                return
            deadline = time.monotonic() + 600
            digest = hashlib.sha256()
            with tempfile.TemporaryDirectory(dir=self.path.parent, prefix="weibu-download-") as td:
                tmp = Path(td) / "update.part"
                with closing(self.fetch(info["downloadUrl"])) as response, tmp.open("xb") as out:
                    _require(response.status == 200)
                    while not self.cancel.is_set():
                        chunk = response.read(128 * 1024)
                        if not chunk:
                            break
                        self.received += len(chunk)
                        _require(self.received <= size and time.monotonic() <= deadline)
                        out.write(chunk)
                        digest.update(chunk)
                    if self.cancel.is_set():
                        self.result["message"] = "下载已取消。"
                        return
                    _require(self.received == size and digest.hexdigest() == info["apkSha256"])
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(tmp, self.path)
            self._save(downloaded=info["apkSha256"])
            self.ready = True
            self.result["message"] = "已核对安装包，等待你确认安装。"
        except NETWORK_ERRORS:
            self.result["message"] = "下载中断或文件校验失败，未安装。请重新下载。"

    def action(self, data):
        kind = data.get("action")
        if kind == "cancel" and len(data) == 1:
            if self.busy == "download":
                self.cancel.set()
            return self.state()
        if not self.lock.acquire(blocking=False):
            return self.state()
        try:
            if kind in ("check", "resume") and len(data) == 1:
                wait = self.prefs["next"] - self.clock()
                if kind == "check" or (self.prefs["auto"] and not 0 < wait <= INTERVAL):
                    self._check()
            elif kind == "automatic" and set(data) == {"action","enabled"} and type(data["enabled"]) is bool:
                self._save(auto=data["enabled"], next=0)
            elif (kind in ("skip","download") and set(data) == {"action","code"} and self.offer
                  and type(data["code"]) is int and data["code"] == self.offer["versionCode"]):
                if kind == "skip":
                    self._save(skip=data["code"])
                else:
                    approved = self.offer
                    self._check()
                    if self.offer == approved:
                        self._download()
            else:
                raise ValueError("Invalid update operation")
        finally:
            self.busy = ""
            self.lock.release()
        return self.state()

    def install_info(self):
        """Recheck withdrawal, exact file and identity immediately before system handoff."""
        if not self.lock.acquire(blocking=False):
            return None
        try:
            if not self.offer or not self.ready:
                return None
            self.busy = "verify"
            current = self._read()
            if current != self.offer or not self._matches(current):
                self.ready, self.offer = False, None
                self.result = {"status":"changed", "message":"版本已变更或文件失效，请重新检查。"}
                self._save(next=0, offer=None, downloaded=None)
                return None
            return {key:current[key] for key in ("versionCode","versionName","apkSha256","apkBytes")}
        except NETWORK_ERRORS:
            self.result["message"] = "无法复核发布状态，请联网后再试。"
            return None
        finally:
            self.busy = ""
            self.lock.release()
