"""Exercise two verified APKs on an explicitly selected, fresh WeibuQuality emulator."""
import argparse
import json
from contextlib import closing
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

from tools import delivery, evidence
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
        self.launch()

    def expect(self, label, *, tap=False, kind="", contains=False):
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            name = "/sdcard/weibu-quality.xml"
            if "dumped" not in self.shell("uiautomator", "dump", name):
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

    def check_database(self, preview):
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
            with closing(sqlite3.connect(Path(td) / name)) as db:
                require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                        and not db.execute("PRAGMA foreign_key_check").fetchall(), "Database damage")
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


def exercise(device, bundles, packages):
    for info in packages.values():
        device.require_new(info["package"])
    device.install(bundles / "preview", packages["preview"])
    device.expect("完成 " + SUBJECT)
    device.shot("today")
    device.expect("完成 " + SUBJECT, tap=True)
    device.expect("撤销完成 " + SUBJECT)
    device.launch()
    device.expect("撤销完成 " + SUBJECT, tap=True)
    device.expect("完成 " + SUBJECT)
    device.expect("规划", tap=True, kind="Button")
    device.expect("日历")
    device.shot("planning")
    device.expect("生长", tap=True, kind="Button")
    device.expect("最近七天")
    device.shot("growth")
    device.expect("今日", tap=True, kind="Button")
    device.expect("与微步聊聊", tap=True, kind="Button")
    device.expect("与微步聊聊", kind="Dialog")
    device.shot("chat")
    device.expect("引用页面内容", tap=True)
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
    device.expect("已保存 · 离线体验不会回复", contains=True)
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
    exercise(device, args.bundles, packages)
    evidence.write(args.out / "android.json", {
        "source": origin, "device": device.device, "actions": device.actions,
        "apks": {v: info["sha256"] for v, info in packages.items()}, "files": evidence.manifest(args.out),
    })


if __name__ == "__main__":
    main()
