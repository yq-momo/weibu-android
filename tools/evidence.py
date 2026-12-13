"""Reconcile a full run with the checked-out commit and its actual evidence files."""
import ast
from binascii import crc32
from collections import Counter
from html import escape
import hashlib
import json
import os
from pathlib import Path
import re
from struct import pack
from urllib.parse import urlsplit
from zipfile import ZipFile

from tools.iteration import ROOT, git
from tools.quality_plan import FAULTS, HTTP, full_checks

WINDOWS_SKIP = "test_preview_sync.PreviewSyncTests.test_persistent_secret_and_exclusive_lock"
HTTP_CHECKS = {
    "real HTTP initial projection", "UI edit -> actual SQLite",
    "complete / refresh / undo / refresh; SQLite status and reversal event verified",
    "navigation plan", "navigation growth", "feedback persisted through actual HTTP and SQLite",
}
SCREENSHOTS = ("01-today", "02-edit", "03-completed", "04-plan", "05-growth",
               "06-feedback", "07-feedback-saved")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(root=ROOT, *, clean=True):
    head, tree, *parents = git(root, "show", "-s", "--format=%H %T %P", "HEAD").split()
    if clean:
        require(not git(root, "status", "--porcelain", "--untracked-files=all"),
                "Full verification requires a clean checkout, including untracked inputs")
        require(not any(line.startswith("S ") or line[:1].islower()
                        for line in git(root, "ls-files", "-v", "-z").split("\0")),
                "Hidden working-tree changes cannot be certified")
    return {"commit": head, "tree": tree, "parents": parents}


def context(source, env=os.environ):
    """Never accept the PR head alone or a checkout with an unexpected parent."""
    event = env.get("GITHUB_EVENT_NAME", "local")
    require(env.get("GITHUB_SHA", source["commit"]) == source["commit"], "Wrong GitHub SHA")
    if event == "pull_request":
        require(source["parents"] == [env["WEIBU_PR_BASE"], env["WEIBU_PR_HEAD"]],
                "Expected the PR merge commit with these exact parents")
    return {**source, "event": event, "run": env.get("GITHUB_RUN_ID", ""),
            "attempt": env.get("GITHUB_RUN_ATTEMPT", "")}


def manifest(out):
    files = {}
    for path in sorted(out.rglob("*")):
        require(not path.is_symlink(), "No links allowed in evidence")
        if path.is_file() and path != out / "report.json":
            require(path.suffix.lower() in {".json", ".log", ".png", ".webm", ".zip", ".md"},
                    "Unexpected evidence file type")
            files[path.relative_to(out).as_posix()] = digest(path)
    return files


def check_units(result, expected, platform):
    passed, skipped = result["passed"], result["skipped"]
    allowed = {WINDOWS_SKIP} if platform == "win32" else set()
    require(result["ok"] is True and passed and set(skipped) <= allowed,
            "Failed, empty or unexpectedly skipped unit tests")
    ids = set(passed) | set(skipped)
    require(len(ids) == result["discovered"] == len(passed) + len(skipped),
            "Incomplete or duplicate unit test results")
    require({name.split(".")[0] for name in ids} == expected, "Unit module coverage mismatch")
    return len(passed)


def check_trace(path, viewport):
    commands, feedback = [], 0
    with ZipFile(path) as trace:
        first = json.loads(trace.read("trace.trace").split(b"\n", 1)[0])
        require(first["options"]["viewport"] == dict(zip(("width", "height"), viewport)),
                "Trace viewport mismatch")
        for line in trace.read("trace.network").splitlines():
            request = json.loads(line)["snapshot"]
            req, res = request["request"], request["response"]
            route = urlsplit(req["url"])
            require(route.hostname == "127.0.0.1" and not re.search(r"session=(?!REDACTED)", route.query),
                    "Unexpected network host or unredacted session")
            if req["method"] != "POST":
                continue
            require(200 <= res["status"] < 300, "Unsuccessful HTTP write")
            body = json.loads(trace.read("resources/" + req["postData"]["_sha1"]))
            if route.path == "/api/command":
                commands.append(body)
            elif route.path == "/api/product-feedback":
                feedback += 1
        require([c["type"] for c in commands] == ["editAction", "complete", "undoComplete"]
                and len({c["actionId"] for c in commands}) == 1 and feedback == 1,
                "Missing, repeated or misdirected browser write")
        frames = [n for n in trace.namelist() if n.endswith(".jpeg")]
        require(frames and trace.testzip() is None, "Missing or corrupt trace frames")
        for name in frames:
            frame = trace.read(name)
            require(frame.startswith(b"\xff\xd8\xff") and frame.endswith(b"\xff\xd9"),
                    "Truncated trace frame")


def check_screenshot(data, viewport):
    """Check the recorded 2x viewport and PNG chunk boundaries, including the final CRC."""
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), "Expected PNG screenshot")
    offset, image_bytes = 8, 0
    while offset + 12 <= len(data):
        length = int.from_bytes(data[offset:offset+4], "big")
        kind = data[offset+4:offset+8]
        end = offset + 8 + length
        require(end + 4 <= len(data) and
                crc32(data[offset+4:end]) == int.from_bytes(data[end:end+4], "big"), "Corrupt screenshot")
        if offset == 8:
            width, height = viewport
            require(kind == b"IHDR" and length == 13 and
                    data[16:24] == pack(">II", 2 * width, 2 * height), "Wrong screenshot viewport")
        if kind == b"IDAT":
            image_bytes += length
        offset = end + 4
        if kind == b"IEND":
            require(length == 0 and offset == len(data) and image_bytes, "Invalid screenshot ending")
            return
    raise ValueError("Truncated screenshot")


def check_http(folder, commit, stage):
    viewport = list(map(int, stage.removeprefix("http-").split("x")))
    data = read(folder / "result.json")
    require(data["commit"] == commit and data["viewport"] == viewport
            and data["result"] == "passed" and data["errors"] == [] and HTTP_CHECKS <= set(data["checks"]),
            "Missing or stale HTTP results")
    check_trace(folder / "trace.zip", viewport)
    for name in SCREENSHOTS:
        check_screenshot((folder / (name + ".png")).read_bytes(), viewport)
    recordings = list((folder / "video").glob("*.webm"))
    require(len(recordings) == 1, "Missing or duplicate video")
    webm = recordings[0].read_bytes()
    require(webm.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in webm[:64]
            and b"\x1f\x43\xb6\x75" in webm[:-100], "Missing WebM header or video cluster")


def check_faults(folder, stage):
    if stage == FAULTS[0]:
        results = read(folder / "results.json")["results"]
        ids = {f"A{n:02}" for n in range(1, 12)}
    else:
        results = [read(folder / "crash.json")]
        ids = {"A12"}
    passed = {r["case"].split("-")[0] for r in results if r["status"] == "PASS"}
    require(passed == ids and len(results) == len(ids), "Missing or failed fault injection")


def check_browser(stage, log):
    """Each literal PASS in a scenario is a promised checkpoint, including both week viewports."""
    script = ROOT / "tests" / (stage + ".py")
    tree = ast.parse(script.read_text(encoding="utf-8"))
    expected = Counter()
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "print" and node.args):
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and str(first.value).startswith("PASS"):
            expected[first.value] += 1
    require(expected, stage + " has no declared browser checkpoints")
    chunks = [log]
    if stage == "browser_week":
        sections = re.split(r"^Chromium [\d.]+ / (\d+x\d+) / HTTP .*?$", log, flags=re.M)
        require(sections[1::2] == ["320x640", "390x844"], "Missing week viewport")
        chunks = sections[2::2]
    for chunk in chunks:
        observed = Counter(line for line in chunk.splitlines() if line.startswith("PASS"))
        require(expected == observed, stage + " has missing or repeated browser checkpoints")
    return sum(expected.values()) * len(chunks)


def summary(out, report):
    """Small human-facing index for the archive and the Actions run page."""
    source = report["source"]
    result = read(out / "units.json")
    checks = read(out / "health.json")
    rows = [
        "## 微步 · " + ("完整验证" if report["mode"] == "full" else "局部反馈"),
        "",
        f"本次执行提交 `{source['commit']}`，事件 `{source['event']}`。",
        "父提交按顺序为 " + "、".join(f"`{p}`" for p in source["parents"]),
        "",
        f"单测通过 {len(result['passed'])} 项，跳过 {len(result['skipped'])} 项。",
        "使用隔离数据库与虚构数据。供应商模型、Android WebView、真机和产品验收另行记录。",
        "",
    ]
    if result["skipped"]:
        rows.extend(f"- 跳过 `{k}`" for k in result["skipped"])
    for name in HTTP:
        if name in report["stages"]:
            rows.append(f"- {name[5:]} 真实 HTTP 操作见 `{name}/`，含截图、录像、Trace 与结果。")
    rows += ["", "| 验证步骤 | 秒 |", "| --- | ---: |"]
    for name, stage in report["stages"].items():
        rows.append(f"| `{name}` | {stage['seconds']} |")
    if checks["review"]:
        rows.extend(["", "### 需研发者判断"])
        rows.extend("- " + escape(hint) for hint in checks["review"])
    (out / "summary.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def check_scenarios(out, commit, stages):
    """The development loop and acceptance use the same success criteria for selected stages."""
    for stage in sorted(stages):
        if stage in HTTP:
            check_http(out / stage, commit, stage)
        elif stage in FAULTS:
            check_faults(out / stage, stage)
        else:
            log = (out / (stage + ".log")).read_text(encoding="utf-8")
            check_browser(stage, log)


def verify(out: Path, source, *, expected_run=None):
    """File digests detect drift. Trust in the producer comes from the workflow, not JSON."""
    report = read(out / "report.json")
    require(report["schema"] == 1 and report["mode"] == "full", "Full evidence required")
    provenance = report["source"]
    require(all(provenance[key] == source[key] for key in source), "Evidence source mismatch")
    if expected_run is not None:
        require((provenance["run"], provenance["attempt"]) == expected_run, "Wrong CI run or attempt")
    require("summary.md" in report["files"] and report["files"] == manifest(out),
            "Evidence missing or modified")
    require(not read(out / "health.json")["errors"], "Engineering checks failed")
    checks = full_checks()
    units = {c for c in checks if c.startswith("test_")}
    steps = (checks - units) | {"preflight", "units"}
    require(set(report["stages"]) == steps and all(
        value["exit"] == 0 for value in report["stages"].values()), "Missing or failed stages")
    check_units(read(out / "units.json"), units, report["platform"])
    check_scenarios(out, source["commit"], checks - units)
    return report
