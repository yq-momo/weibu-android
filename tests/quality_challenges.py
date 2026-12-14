"""Opt-in counterexamples on disposable copies. Never mutate a checkout or run real models."""
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
HISTORY = "0b6a99bed9f6293a6bb54af68ae1b582bd63ca91"
ADAPTER = """
import browser_week as week
from pathlib import Path
from tempfile import TemporaryDirectory
with TemporaryDirectory() as td, week.sync_playwright() as pw:
    db = Path(td) / "demo.sqlite"
    week.build_fixture(db)
    browser = pw.chromium.launch()
    with week.session(browser, db, 320, 640) as (page, network):
        page.locator("[data-check]").first.wait_for()
        week.adapter_receipts(page)
    browser.close()
"""


@contextmanager
def injected(path, before, after):
    original = path.read_bytes()
    if original.count(before) != 1:
        raise ValueError(f"Revisit fault anchor in {path.name}")
    try:
        path.write_bytes(original.replace(before, after))
        yield
    finally:
        path.write_bytes(original)


def challenge(root, name, fault, command, diagnostic):
    env = dict(os.environ, PYTHONPATH=str(root / "tests"), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")

    def execute():
        return subprocess.run([sys.executable, *command], cwd=root, env=env, timeout=90,
                              capture_output=True, text=True, encoding="utf-8")

    start = time.monotonic()
    control = execute()
    if control.returncode:
        raise RuntimeError(f"{name}: clean control failed\n{control.stderr[-900:]}")
    with fault:
        altered = execute()
        if altered.returncode != 1 or diagnostic not in altered.stderr:
            raise RuntimeError(f"{name}: missed fault or wrong failure\n{altered.stderr[-900:]}")
    print(json.dumps({"case": name, "control_exit": 0, "fault_exit": 1, "detected": diagnostic,
                      "seconds": round(time.monotonic() - start, 2)}, ensure_ascii=False), flush=True)


def main():
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        raise RuntimeError("Assertions required")
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    archive = subprocess.check_output(["git", "archive", sha, "modules", "frontend", "preview",
        "tests", "tools", "prepare_android.py", "server.py", "release-channel.json", "weibu-v0.10.sqlite"],
        cwd=ROOT)
    old = subprocess.check_output(["git", "show", HISTORY + ":frontend/core/business.js"], cwd=ROOT)
    print(json.dumps({"tested_commit": sha, "historical_file_from": HISTORY}), flush=True)
    with TemporaryDirectory() as td:
        root = Path(td)
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            files.extractall(root, filter="data")
        for name, path, before, after, test, message in [
            ("edited seed accepted", "seed_guard", b"if sha256(contents).hexdigest() != SEED_SHA256:",
             b"if False:", "test_seed_integrity", "AssertionError: RuntimeError not raised"),
            ("connection leak", "service", b"self.c.close()", b"pass",
             "test_recovery.RecoveryTests.test_legacy_and_future_schema_versions_fail_closed",
             "AssertionError: ProgrammingError not raised"),
            ("denied batch accepted", "gateway", b"policy[COMMAND_GROUP[c['type']]]=='deny'",
             b"False", "test_permissions_rc6.PermissionsTests.test_deny_batch_is_atomic_and_manual_still_allowed",
             "AssertionError: '当前 AI 权限禁止' not found"),
        ]:
            challenge(root, name, injected(root / "modules" / (path + ".py"), before, after),
                      ["-m", "unittest", test], message)
        page = root / "frontend/core/business.js"
        # The current UI reads unresolvedChecks before the first row appears. Replacing the
        # entire module with RC7 would fail during rendering, never exercising a lost receipt.
        def command(source):
            start = source.index(b"async function commandBusiness(")
            end = source.index(b"window.weibuData =", start)
            return source[start:end]

        challenge(root, "historical receipt source mismatch", injected(page, command(page.read_bytes()), command(old)),
                  ["-c", ADAPTER], "AssertionError: {'error': 'lost receipt'")


if __name__ == "__main__":
    main()
