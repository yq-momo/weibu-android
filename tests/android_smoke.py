"""Exercise two verified APKs on an explicitly selected, fresh WeibuQuality emulator."""
import argparse
import json
from contextlib import closing, contextmanager
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import db_snapshot, delivery, evidence
from tools.evidence import require

MESSAGE = "WeibuOfflineQA"
SUBJECT = "选出老街的 6 张照片"
EVENT = "和林岚逛花市"


class Emulator:
    def __init__(self, serial, port, folder):
        require(re.fullmatch(r"emulator-\d+", serial), "Only a disposable Android emulator is allowed")
        self.prefix = ["adb", "-P", str(port), "-s", serial]
        self.folder = folder
        avd = self.adb("emu", "avd", "name").splitlines()[0]
        require(avd.startswith("WeibuQuality") and self.shell("getprop", "ro.kernel.qemu") == "1",
                "Select a fresh AVD whose name starts with WeibuQuality")
        self.package = None
        self.actions = []
        self.observations = []
        self.edits = {}
        width, height = map(int, re.findall(r"\d+", self.shell("wm", "size").splitlines()[-1]))
        density = int(self.shell("wm", "density").split()[-1])
        self.device = {
            "api": self.shell("getprop", "ro.build.version.sdk"),
            "webview": next(line.strip() for line in self.shell("dumpsys", "webviewupdate").splitlines()
                            if "Current WebView package" in line),
            "pixels": [width, height], "density": density, "width_dp": round(width * 160 / density),
        }

    def adb(self, *args, binary=False):
        raw = subprocess.check_output(self.prefix + list(map(str, args)), timeout=90)
        return raw if binary else raw.decode("utf-8").strip()

    def shell(self, *args):
        return self.adb("shell", *args)

    def launch(self):
        self.shell("am", "force-stop", self.package)
        result = self.shell("am", "start", "-W", "-n", self.package + "/com.weibu.local.MainActivity")
        require("Status: ok" in result, "Android could not start the package")
        self.pid = self.shell("pidof", self.package)
        require(self.pid.isdecimal(), "No unique application process")
        self.actions.append("cold start " + self.package)

    def require_new(self, package):
        require(package in ("com.weibu.local.preview", "com.weibu.local.candidate"), "Wrong test package")
        installed = self.shell("pm", "list", "packages", "-u")
        require("package:android" in installed.splitlines(), "Cannot inspect emulator packages")
        require("package:" + package not in installed.splitlines(),
                "Existing install left untouched. Start a fresh emulator.")

    def install(self, directory, info):
        package = info["package"]
        self.require_new(package)
        require("Success" in self.adb("install", directory / info["apk"]), "APK installation failed")
        self.package = package
        path = self.shell("pm", "path", package).removeprefix("package:")
        require(re.fullmatch(r"/data/app/[A-Za-z0-9_+~/=.-]+/base.apk", path), "Unexpected APK location")
        require(self.shell("sha256sum", path).split()[0] == info["sha256"], "Installed APK differs")
        self.launch()

    def observer_exited(self, exc):
        """Permit one fresh read only when the Android observer itself crashed, not the app."""
        lines = (exc.output or b"").splitlines()
        if exc.returncode != 137 or not lines or not lines[0].isdigit():
            return False
        observer = lines[0].decode("ascii")
        log = self.shell("logcat", "-b", "crash", "-d", "--pid=" + observer, "-s", "AndroidRuntime:E")
        if ("FATAL EXCEPTION: UiAutomation" not in log
                or "java.lang.RuntimeException: Bad file descriptor" not in log
                or self.shell("pidof", self.package) != self.pid):
            return False
        self.observations.append({"step": len(self.actions), "observer": observer, "exit": 137,
                                  "reason": "UiAutomation Bad file descriptor", "app_pid": self.pid})
        print("Observer exited 137. Re-reading controls once without repeating input.", flush=True)
        return True

    def expect(self, label, *, tap=False, kind="", contains=False, reveal=False):
        deadline = time.monotonic() + 35
        reread = False
        while time.monotonic() < deadline:
            name = "/sdcard/weibu-quality.xml"
            try:
                # exec preserves the printed PID. Never retry a tap, text entry or command.
                status = self.shell("echo $$ && exec uiautomator dump " + name)
            except subprocess.CalledProcessError as exc:
                if reread or not self.observer_exited(exc):
                    raise
                reread = True
                continue
            if not status.endswith("dumped to: " + name):
                self.observations.append({"step": len(self.actions), "reason": "control tree unavailable"})
                continue
            tree = ElementTree.fromstring(self.adb("exec-out", "cat", name, binary=True))
            for node in tree.iter("node"):
                if node.get("package") != self.package or not node.get("class").endswith(kind):
                    continue
                value = node.get("text") or node.get("content-desc") or ""
                if not (label in value if contains else value.startswith(label)):
                    continue
                left, top, right, bottom = map(int, re.findall(r"-?\d+", node.get("bounds")))
                if right <= left or bottom <= top:
                    # Older WebViews expose offscreen details with a zero-size rectangle.
                    if reveal:
                        width, height = self.device["pixels"]
                        self.shell("input", "swipe", width // 2, height * 2 // 3,
                                   width // 2, height // 3, 450)
                        self.actions.append("scroll to " + label)
                        reveal = False
                        break
                    continue
                if tap:
                    require(node.get("enabled") == "true", "Disabled control " + label)
                    self.shell("input", "tap", (left + right) // 2, (top + bottom) // 2)
                self.actions.append(("tap " if tap else "visible ") + (label or kind))
                print(self.actions[-1], flush=True)
                return
        raise ValueError("Missing Android control " + label)

    def shot(self, name):
        image = self.adb("exec-out", "screencap", "-p", binary=True)
        require(image.startswith(b"\x89PNG"), "Screenshot failed")
        (self.folder / (name + ".png")).write_bytes(image)

    @contextmanager
    def database(self, preview):
        # Read only this run's synthetic install, after a stop. No database goes into evidence.
        self.shell("am", "force-stop", self.package)
        name = "preview-week.sqlite" if preview else "weibu.sqlite"
        files = self.shell("run-as", self.package, "ls", "files").splitlines()
        require(name in files, "Missing database")
        with TemporaryDirectory() as td:
            for file in (name, name + "-wal", name + "-shm"):
                if file in files:
                    data = self.adb("exec-out", "run-as", self.package, "cat", "files/" + file, binary=True)
                    (Path(td) / file).write_bytes(data)
            copy = Path(td) / "verified.sqlite"
            db_snapshot.snapshot(Path(td) / name, copy)
            with closing(sqlite3.connect(copy.as_uri() + "?immutable=1", uri=True)) as db:
                yield db

    def edit_state(self):
        with self.database(True) as db:
            subject, = db.execute("""
                SELECT id, estimated_minutes, note, completion_criterion, status FROM actions WHERE title=?
            """, (SUBJECT,))
            receipts, edits = db.execute("""
                SELECT count(*), count(*) FILTER (WHERE command_type='editAction') FROM command_receipts
            """).fetchone()
            revision = db.execute("SELECT revision FROM app_state WHERE id=1").fetchone()[0]
            return {"id": subject[0], "minutes": subject[1], "note": subject[2], "criterion": subject[3],
                    "status": subject[4], "revision": revision, "receipts": receipts, "edits": edits}

    def check_database(self, preview):
        with self.database(preview) as db:
            if preview:
                rows = db.execute("""
                    SELECT a.status FROM actions a JOIN execution_events c ON a.id = c.action_id
                    JOIN execution_events u ON u.reverses_event_id = c.id AND u.action_id = a.id
                    WHERE a.title = ? AND c.kind = 'completed' AND u.kind = 'undone'
                """, (SUBJECT,)).fetchall()
                require(rows == [("pending",)], "Completion and undo do not agree with the journal")
                messages = db.execute("""
                    SELECT c.refs_json FROM raw_inputs r JOIN chat_context c ON c.input_id = r.id
                    WHERE r.text = ?
                """, (MESSAGE,)).fetchall()
                require(len(messages) == 1, "Offline message was lost or duplicated")
                refs = [(r["type"], r["id"]) for r in json.loads(messages[0][0])]
                events = db.execute("SELECT id FROM calendar_events WHERE title = ?", (EVENT,)).fetchall()
                require(len(events) == 1 and refs == [("calendar", events[0][0])],
                        "Offline message did not retain the selected calendar event")
                self.actions.append("single offline message with calendar reference")
            else:
                for table in ("actions", "items", "raw_inputs"):
                    require(not db.execute(f"SELECT 1 FROM {table}").fetchone(), "Candidate contains data")
        self.actions.append("SQLite integrity and " + ("reversal" if preview else "empty candidate"))


def exercise_editor(device):
    """Check the two opposite decisions against the same real, persistent WebView storage."""
    def open_editor():
        device.launch()
        device.expect("展开或收起详情 " + SUBJECT, tap=True, contains=True)
        device.expect("编辑待办", tap=True, kind="Button", reveal=True)
        device.expect("取消", kind="Button")

    initial = device.edits["before"] = device.edit_state()
    require(initial["minutes"] == 25 and initial["status"] == "pending", "Unexpected edit fixture")
    open_editor()
    device.expect("45 分钟", tap=True)
    device.shell("input", "keyevent", "BACK")
    device.actions.append("system back on unsaved edit")
    device.expect("有未保存的修改", contains=True)
    device.shot("edit-warning")
    device.expect("取消", tap=True, kind="Button")
    device.expect("完成 " + SUBJECT)
    device.launch()
    device.expect("完成 " + SUBJECT)
    device.edits["cancel"] = device.edit_state()
    require(device.edits["cancel"] == initial, "Cancelled edit was persisted")
    device.actions.append("cancel preserved duration, revision and receipts")

    open_editor()
    device.expect("30 分钟", tap=True)
    device.expect("保存", tap=True, kind="Button")
    device.expect("完成 " + SUBJECT)
    device.launch()
    device.expect("完成 " + SUBJECT)
    device.shot("edit-saved")
    device.edits["save"] = device.edit_state()
    expected = dict(initial, minutes=30, revision=initial["revision"] + 1,
                    receipts=initial["receipts"] + 1, edits=initial["edits"] + 1)
    require(device.edits["save"] == expected, "Save must commit exactly one duration edit")
    device.actions.append("one duration edit preserved note and criterion")
    device.launch()


def exercise(device, bundles, packages):
    for info in packages.values():
        device.require_new(info["package"])
    device.install(bundles / "preview", packages["preview"])
    device.expect("完成 " + SUBJECT)
    device.shot("today")
    exercise_editor(device)
    device.expect("完成 " + SUBJECT, tap=True)
    device.expect("撤销完成 " + SUBJECT)
    device.launch()
    device.expect("撤销完成 " + SUBJECT, tap=True)
    device.expect("完成 " + SUBJECT)
    device.expect("规划", tap=True, kind="Button")
    device.expect("日历")
    device.shot("planning")
    device.expect("生长", tap=True, kind="Button")
    device.expect("打开一日笺", contains=True, kind="Button")
    device.shot("growth")
    device.expect("今日", tap=True, kind="Button")
    device.expect("与微步聊聊", tap=True, kind="Button")
    device.expect("与微步聊聊", kind="Dialog")
    device.shot("chat")
    device.expect("引用页面内容", tap=True)
    device.expect("规划", tap=True, kind="Button")
    device.expect(EVENT, tap=True, kind="ToggleButton", contains=True)
    device.expect("已选 1 项", tap=True, kind="ToggleButton", contains=True)
    device.expect("移除引用", contains=True)
    device.expect("", tap=True, kind="EditText")
    device.shell("input", "text", MESSAGE)
    device.expect(MESSAGE, kind="EditText", contains=True)
    device.shot("chat-input")
    device.shell("input", "keyevent", "BACK")
    device.expect("发送", tap=True, kind="Button")
    device.expect(MESSAGE, contains=True)
    device.expect("已保存消息 · 离线体验不会处理", contains=True)
    device.shot("chat-saved")
    device.check_database(True)
    device.install(bundles / "candidate", packages["candidate"])
    device.expect("今天还没有待办")
    device.shot("empty")
    device.check_database(False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--adb-port", type=int, default=5037)
    for name in ("proof", "bundles", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    origin = delivery.provenance(args.proof)
    packages = delivery.verify_bundles(args.bundles, ("preview", "candidate"), origin)
    args.out.mkdir(parents=True)
    device = Emulator(args.serial, args.adb_port, args.out)
    result = {
        "source": origin, "device": device.device, "actions": device.actions,
        "apks": {v: info["sha256"] for v, info in packages.items()},
        "observations": device.observations, "edits": device.edits,
    }
    try:
        exercise(device, args.bundles, packages)
    except (ValueError, OSError, subprocess.SubprocessError, sqlite3.Error, ElementTree.ParseError) as exc:
        evidence.write(args.out / "incomplete.json", {**result, "failure": type(exc).__name__})
        raise
    evidence.write(args.out / "android.json", {**result, "files": evidence.manifest(args.out)})


if __name__ == "__main__":
    main()
