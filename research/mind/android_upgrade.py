"""In-place update of two signed test APKs, only on a fresh disposable AVD.

Use verified, clean *local* checkouts of the UI base and the candidate. The
official smoke creates all state in this process. No pre-existing package or
user database is opened. Never pass release artifacts or a personal device.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from android_smoke import Emulator, MESSAGE, SUBJECT, exercise
from android_paths import target, verify_business
from tools import evidence
from tools.evidence import require

BASE = "8c85b97d4c28294c605fa42eafc291511b181614"
PROVIDE = """
from tools import delivery
from pathlib import Path
import json, sys
provenance = delivery.provenance(Path(sys.argv[1]))
packages = delivery.verify_bundles(Path(sys.argv[2]), ('preview', 'candidate'), provenance)
print(json.dumps(dict(origin=provenance, packages=packages)))
"""


def verified(proof: Path, bundles: Path, *, base=None):
    proof, bundles = proof.resolve(strict=True), bundles.resolve(strict=True)
    root = proof.parent.parent
    require(proof.parent.name == "preview-evidence" and bundles.parent == proof.parent,
            "Supply a local pair of verified artifacts in the checkout's preview-evidence/")
    source = evidence.identity(root)
    if base:
        require(source["commit"] == base, "Unexpected UI base")
    result = json.loads(subprocess.check_output(
        [sys.executable, "-B", "-c", PROVIDE, str(proof), str(bundles)], cwd=root))
    require(result["origin"]["source_sha"] == source["commit"], "Provenance mismatch")
    return result["origin"], result["packages"]


def table_stats(device, preview):
    """Hash type-preserving row encodings in stable order. Export counts and digests only."""
    with device.database(preview) as db:
        tables = [x[0] for x in db.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'")]
        result = {}
        for table in sorted(tables):
            require(re.fullmatch(r"[a-zA-Z0-9_]+", table), "Unexpected table name")
            rows = sorted(hashlib.sha256(repr(tuple(row)).encode()).digest()
                          for row in db.execute(f'SELECT * FROM "{table}"'))
            result[table] = dict(n=len(rows), digest=hashlib.sha256(b"".join(rows)).hexdigest())
        return result


def upgrade(device, directory, info):
    require(device.package == info["package"], "Wrong target")
    require("Success" in device.adb("install", "-r", directory / info["apk"]),
            "In-place update failed")
    location = device.shell("pm", "path", device.package).removeprefix("package:")
    require(re.fullmatch(r"/data/app/[A-Za-z0-9_+~/=.-]+/base.apk", location), "Wrong location")
    require(device.shell("sha256sum", location).split()[0] == info["sha256"], "Wrong APK")
    device.actions.append("in-place update " + device.package)
    device.launch()


def compare(device, bundles, variant, info, evidence_row):
    preview = variant == "preview"
    device.package = info["package"]
    before = table_stats(device, preview)
    require("mind_days" not in before, "Base already has extension data")
    evidence_row["before"] = before
    upgrade(device, bundles / variant, info)
    device.expect("完成 " + SUBJECT if preview else "今天还没有待办")
    device.shot("updated-" + variant)
    if preview:
        device.expect("与微步聊聊", tap=True, kind="Button")
        device.expect(MESSAGE, contains=True)
        device.shot("updated-history")
        device.launch()
        device.expect("完成 " + SUBJECT)
        device.expect("规划", tap=True, kind="Button")
        device.expect("记日程", tap=True, contains=True, reveal=True)
        device.expect("保存日程", kind="Button", reveal=True)
        device.shot("updated-calendar")
        edited = device.edit_state()
        for key in ("id", "minutes", "criterion", "note", "status"):
            require(edited[key] == device.edits["save"][key], f"Edited action changed in {key}")
    device.check_database(preview)
    after = table_stats(device, preview)
    evidence_row["after"] = after
    require({"mind_days", "mind_preferences", "mind_receipts", "mind_calendar_facts"} <= after.keys(),
            "Expected new settings, receipts and calendar extensions")
    changed = [k for k, v in before.items() if v != after.get(k)]
    require(not changed, f"Existing rows changed in {changed}")
    if not preview:
        verify_business(device, [])
        target(device)
        evidence_row["newGoal"] = verify_business(device, [1])
    print("Preserved", variant, len(before), "tables and", sum(v["n"] for v in before.values()), "rows")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial", required=True)
    p.add_argument("--adb-port", type=int, default=5037)
    p.add_argument("--base-sha", default=BASE)
    for arg in ("old-proof", "old-bundles", "proof", "bundles", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    args = p.parse_args()
    require(re.fullmatch("[a-f0-9]{40}", args.base_sha), "Pin a full UI base SHA")
    old, first = verified(args.old_proof, args.old_bundles, base=args.base_sha)
    new, last = verified(args.proof, args.bundles)
    require(old["source_sha"] != new["source_sha"], "Select two different commits")
    for variant, package in (("preview", "com.weibu.local.preview"), ("candidate", "com.weibu.local.candidate")):
        require(first[variant]["package"] == last[variant]["package"] == package, "Use test builds")
        require(first[variant]["certificate_sha256"] == last[variant]["certificate_sha256"],
                "Do not uninstall on signature conflict")
    args.out.mkdir(parents=True, exist_ok=False)
    d = Emulator(args.serial, args.adb_port, args.out)
    avd = d.adb("emu", "avd", "name").splitlines()[0]
    require(re.fullmatch(r"WeibuQualityMind(?:30|35)Upgrade[A-Za-z0-9]*", avd), "Use a fresh upgrade AVD")
    report = dict(old=old, new=new, device=d.device, actions=d.actions, observations=d.observations,
                  edits=d.edits, variants={}, passed=False)
    try:
        exercise(d, args.old_bundles, first)
        for variant in ("preview", "candidate"):
            row = report["variants"][variant] = dict(old=first[variant]["sha256"], new=last[variant]["sha256"])
            compare(d, args.bundles, variant, last[variant], row)
        report["passed"] = True
    except Exception:
        d.shot("interrupted")
        raise
    finally:
        evidence.write(args.out / "upgrade.json", dict(report, files=evidence.manifest(args.out)))


if __name__ == "__main__":
    main()
