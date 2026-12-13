"""One entry point for change-aware feedback and unconditional candidate verification."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules.seed_guard import require_empty_seed
from prepare_android import validate_android
from tools import evidence, health, iteration, quality_plan as routes
from tools.evidence import require


def changes(base):
    commit = iteration.git(ROOT, "rev-parse", "--verify", "--end-of-options", base + "^{commit}").strip()
    return iteration.paths_at(ROOT, commit)[0]


def preflight(out, changed):
    info = health.inspect(ROOT, changed)
    evidence.write(out / "health.json", info)
    for hint in info["review"]:
        print("REVIEW", hint)
    require(not info["errors"], "\n".join(info["errors"]))
    require_empty_seed(ROOT / "weibu-v0.10.sqlite")
    mirror = validate_android()
    require(mirror.ok, f"Check sources and run python prepare_android.py if appropriate. {mirror}")


def run_stage(name, args, out, env):
    started = time.monotonic()
    print(f"> {name}", flush=True)
    try:
        task = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, env=env, timeout=360,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        code, raw = task.returncode, task.stdout
    except subprocess.TimeoutExpired as exc:
        code, raw = 124, (exc.stdout or b"") + b"\nTimeout"
    log = raw.decode("utf-8", "replace").replace(str(ROOT), ".")
    log = re.sub(r"session=[\w-]+", "session=REDACTED", log)
    (out / (name + ".log")).write_text(log, encoding="utf-8")
    elapsed = round(time.monotonic() - started, 2)
    print(f"  exit={code}  {elapsed}s", flush=True)
    if code:
        print(log[-3200:])
    return {"exit": code, "seconds": elapsed}


def scenario(name, out, env):
    folder = out / name
    if name in routes.HTTP:
        return run_stage(name, ["tests/preview_acceptance.py"], out,
                         dict(env, WEIBU_PREVIEW_OUT=str(folder), WEIBU_VIEWPORT=name[5:]))
    args = ["tests/" + name + ".py"]
    if name in routes.FAULTS:
        args.extend([".", folder])
    elif name == "browser_chat_queue":
        args.append(folder)
    return run_stage(name, args, out, dict(env, WEIBU_SCREENSHOTS=str(folder)))


def run(out, *, quick=None, changed=()):
    full = quick is None
    source = evidence.context(evidence.identity(clean=full))
    checks = routes.full_checks() if full else set(quick["checks"])
    out.mkdir(exist_ok=False, parents=True)
    print("Evidence", out, flush=True)
    start = time.monotonic()
    preflight(out, changed)
    stages = {"preflight": {"exit": 0, "seconds": round(time.monotonic() - start, 2)}}
    report = {
        "schema": 1, "source": source, "mode": "full" if full else "quick",
        "platform": sys.platform, "python": sys.version.split()[0], "stages": stages,
        "time_utc": datetime.now(timezone.utc).isoformat(),
    }
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", GITHUB_SHA=source["commit"])
    for key in ("GH_TOKEN", "GITHUB_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "PYTHONPATH"):
        env.pop(key, None)
    units = {c for c in checks if c.startswith("test_")}
    args = ["tests/quality_units.py", out / "units.json"]
    if not full:
        args.extend(sorted(units))
    try:
        stages["units"] = run_stage("units", args, out, env)
        require(stages["units"]["exit"] == 0, "Unit suite failed")
        result = evidence.read(out / "units.json")
        count = evidence.check_units(result, units, sys.platform)
        print(f"{count} tests passed. Skipped: {list(result['skipped'])}")
        if checks - units and not env.get("CHROMIUM"):
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                env["CHROMIUM"] = pw.chromium.executable_path
        order = [c for c in routes.HTTP if c in checks] + sorted(checks - units - set(routes.HTTP))
        for name in order:
            stages[name] = scenario(name, out, env)
        failures = [s for s in stages if stages[s]["exit"]]
        require(not failures, f"Failed checks: {failures}")
        if full:
            require(evidence.context(evidence.identity()) == source, "Source changed during tests")
        else:
            evidence.check_scenarios(out, source["commit"], checks - units)
        evidence.summary(out, report)
        report["files"] = evidence.manifest(out)
    finally:
        report["seconds"] = round(time.monotonic() - start, 2)
        evidence.write(out / "report.json", report)
    if full:
        evidence.verify(out, source)
    print(f"{report['mode']} passed in {report['seconds']}s on {source['commit']}")
    if not full:
        print("Development feedback only. Run full on a clean commit before delivery.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for name in ("plan", "quick", "full", "verify"):
        sub = commands.add_parser(name)
        if name in ("plan", "quick"):
            sub.add_argument("--base", default="origin/main", help="Git ref, including local edits")
            sub.add_argument("--extra", action="append", default=[], help="Add a test module or stage")
        if name == "plan":
            sub.add_argument("--paths", nargs="+", help="Simulate repo-relative paths instead of Git")
        else:
            sub.add_argument("--out", type=Path, required=name == "verify")
        if name == "verify":
            sub.add_argument("--push-run", nargs=2, metavar=("ID", "ATTEMPT"))
    args = parser.parse_args()
    require(__debug__ and not os.getenv("PYTHONOPTIMIZE"), "Use Python without -O or PYTHONOPTIMIZE")
    if args.mode == "verify":
        expected = evidence.identity()
        if args.push_run:
            expected["event"] = "push"
        evidence.verify(args.out, expected, expected_run=tuple(args.push_run) if args.push_run else None)
        print("Verified full evidence for", expected["commit"])
        return
    quick, changed = None, set()
    if args.mode in ("plan", "quick"):
        changed = set(getattr(args, "paths", None) or changes(args.base))
        quick = routes.plan(changed, args.extra)
        print(json.dumps(quick, ensure_ascii=False, indent=2), flush=True)
        if args.mode == "plan":
            return
    elif os.environ.get("WEIBU_PR_BASE"):
        changed = changes(os.environ["WEIBU_PR_BASE"])
    elif (parents := evidence.identity()["parents"]):
        changed = changes(parents[0])
    out = args.out or ROOT / "preview-evidence" / (args.mode + "-" + uuid4().hex[:12])
    run(out.resolve(), quick=quick, changed=changed)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Quality check stopped: {exc}") from exc
