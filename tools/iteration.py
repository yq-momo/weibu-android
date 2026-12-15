"""Read-only overlap and regression hints for a plan, local team or PR checkout."""
import argparse
from collections import defaultdict
from html import escape
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ANDROID = "android/app/src/main/"
PAGE = {"frontend/index.html", "modules/chat_queue_ui.js", "modules/page_assets.py"}
ASSETS = {
    "index.html": PAGE,
    "weibu-seed.sqlite": {"weibu-v0.10.sqlite"},
    "release-channel.json": {"release-channel.json"},
}


def touches_page(paths):
    """Include a removed or renamed source even when it no longer exists on disk."""
    return any(p in PAGE or (p.startswith("frontend/") and
               PurePosixPath(p).suffix in {".js", ".css", ".webp", ".ttf", ".woff2"}) for p in paths)


def sources(path):
    """Generated destinations are integrated once, never assigned as source work."""
    relative = PurePosixPath(path)
    if str(relative.parent) == ANDROID + "python" and relative.suffix == ".py":
        return {relative.name if relative.name == "server.py" else "modules/" + relative.name}
    if str(relative.parent) == ANDROID + "assets":
        return ASSETS.get(relative.name, set())
    return set()


def cases(paths):
    """Reuse actual case IDs and test entry points. Hints never filter the full suite."""
    tests = {PurePosixPath(p).name for p in paths if p.startswith("tests/")}
    # A direct Python import is evidence of a dependency, not a full call graph.
    modules = {Path(p).stem for p in paths if p.endswith(".py")
               and (p.startswith("modules/") or p in {"server.py", "prepare_android.py"})}
    for script in (ROOT / "tests").glob("*.py"):
        if script.name.startswith(("test_", "browser_")) and modules:
            names = re.findall(r"^\s*(?:from|import)\s+(?:modules\.)?(\w+)",
                               script.read_text(encoding="utf-8"), re.M)
            if modules.intersection(names):
                tests.add(script.name)
    if touches_page(paths):
        tests.update(("test_page_assets.py", "browser_adaptive_actions_rc8.py",
                      "browser_chat_queue.py", "browser_week.py", "preview_acceptance.py"))
    # Preview entry points and fixtures are outside the mirrored Python tree.
    if paths.intersection({"preview/week.py", "preview/preview_runtime.py", "tools/preview_local.py",
                           "tests/weekday_fixture.py", "tests/preview_fixtures.py", "modules/seed_guard.py",
                           "weibu-v0.10.sqlite", "prepare_android.py", "android/app/build.gradle"}):
        tests.add("test_offline_preview.py")
    if "weibu-v0.10.sqlite" in paths:
        tests.update(("test_journal_fields.py", "test_preview_infrastructure.py"))
    return regression_ids(tests)


def regression_ids(tests):
    """Attach case IDs for navigation. The index never limits test discovery."""
    found = {}
    for row in (ROOT / "tests/REGRESSIONS.md").read_text(encoding="utf-8").splitlines():
        if row.startswith("| WB-"):
            key, _, entries = (cell.strip() for cell in row.split("|")[1:4])
            matches = tests.intersection(re.findall(r"[A-Za-z0-9_]+\.py\b", entries))
            if matches:
                found[key] = sorted(matches)
    return found


def needs_mirror(paths):
    return (any(sources(p) for p in paths) or touches_page(paths)
            or bool(paths & {"weibu-v0.10.sqlite", "release-channel.json",
                             "prepare_android.py", "server.py"})
            or any(PurePosixPath(p).parent == PurePosixPath("modules")
                   and p.endswith(".py") for p in paths))


def analyze(lanes):
    owners = defaultdict(list)
    mirrors, orphan = set(), set()
    for name, files in lanes.items():
        for path in sorted(set(files)):
            original = sources(path)
            if original:
                mirrors.add(path)
                page_sources = original is PAGE and touches_page(files)
                if not (page_sources or original.intersection(files) or "prepare_android.py" in files):
                    orphan.add(path)
            else:
                owners[path].append(name)
    paths = set(owners)
    sync = bool(mirrors) or needs_mirror(paths)
    return {
        "shared": {p: sorted(v) for p, v in sorted(owners.items()) if len(v) > 1},
        "independent": {n: sorted(p for p in paths if owners[p] == [n]) for n in lanes},
        "generated_count": len(mirrors), "mirror_without_source": sorted(orphan),
        "prepare_android": sync, "cases": cases(paths),
    }


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root).decode("utf-8", "surrogateescape")


def paths_at(root, base, committed=False):
    head = git(root, "rev-parse", "--verify", "HEAD").strip()
    fork = git(root, "merge-base", base, head).strip()
    # --no-renames includes both sides when ownership changes with a rename.
    files = set(git(root, "diff", "--name-only", "--no-renames", "-z", fork, head).split("\0"))
    if not committed:
        for cmd in (("diff", "--name-only", "--no-renames", "-z", "HEAD"),
                    ("diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD"),
                    ("ls-files", "--others", "--exclude-standard", "-z")):
            files.update(git(root, *cmd).split("\0"))
    return files - {""}, {"head": head, "fork": fork, "behind_base": fork != base}


def team_roots(root, topic):
    roots = {}
    prefix = "refs/heads/team/" + topic + "/"
    for record in git(root, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        data = dict(field.split(" ", 1) for field in record.split("\0") if " " in field)
        ref = data.get("branch", "")
        if ref.startswith(prefix):
            roots[ref[len(prefix):]] = Path(data["worktree"])
    if not roots:
        raise ValueError("没有找到这个主题的本地工作树，请核对主题和分支")
    return roots


def compare_prs(paths, peers, current):
    """Read gh JSON without executing or checking out any peer's code."""
    hits, partial = {}, []
    for peer in peers:
        number = int(peer["number"])
        if current == number:
            continue
        files = {entry["path"] for entry in peer["files"]}
        if len(files) != peer["changedFiles"]:
            partial.append(number)
        overlap = sorted(p for p in paths & files if not sources(p))
        if overlap:
            hits[str(number)] = {"paths": overlap, "head": peer["headRefOid"]}
    return {"peers": hits, "partial": partial, "limit_reached": len(peers) >= 100}


def display(report):
    lines = ["并行检查只提示文件交集与历史用例，未验证行为或授权合并。"]
    if "base" in report:
        lines.append("基线 " + report["base"])
        for name, state in report["revisions"].items():
            lines.append(f"{name} {state['head']}" +
                         ("  尚未包含最新基线，整合时复验" if state["behind_base"] else ""))
    for name, paths in report["independent"].items():
        label = "单组负责" if len(report["independent"]) > 1 else "涉及"
        lines.append(f"{name} {label} {len(paths)} 个非生成文件")
    for path, names in report["shared"].items():
        lines.append("指定一人负责 " + path + " ← " + "、".join(names))
    for number, peer in report.get("peers", {}).items():
        lines.append(f"同一路径也见 PR #{number} ({peer['head'][:8]})，请核对分工或整合关系")
        lines.extend("  " + path for path in peer["paths"])
    if report.get("partial") or report.get("limit_reached"):
        lines.append("候选或文件列表可能截断，不能据此排除重叠。")
    if report["prepare_android"]:
        lines.append("由整合者统一生成 Android 镜像并用 --check 核对。")
    for path in report["mirror_without_source"]:
        lines.append("发现缺少对应源改动的镜像，请核对 " + path)
    if report["cases"]:
        lines.append("关联回归见 tests/REGRESSIONS.md")
        lines.extend(key + "  " + ", ".join(tests) for key, tests in report["cases"].items())
    # A path supplied by a peer may contain line breaks or terminal controls.
    return "\n".join(line if line.isprintable() else repr(line) for line in lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--lane", action="append", nargs="+", metavar="NAME_OR_PATH",
                        help="按组传入名称和预计修改的路径，可重复使用")
    source.add_argument("--team", help="读取本地 team/<主题>/* 工作树，含未提交改动")
    source.add_argument("--committed", action="store_true", help="只比较当前提交与基线")
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--peers", type=Path, help="读取 gh pr list 导出的同目标候选 JSON")
    parser.add_argument("--current-pr", type=int, help="排除当前 PR")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--summary", action="store_true", help="生成可写入 GitHub 摘要的文本")
    args = parser.parse_args()
    try:
        if args.lane:
            lanes = {}
            for name, *files in args.lane:
                if name in lanes or not files:
                    parser.error("每组需要不重复的名称和至少一个仓库相对路径")
                if any(p.startswith("/") or ".." in PurePosixPath(p).parts for p in files):
                    parser.error("请使用仓库相对路径")
                lanes[name] = {str(PurePosixPath(p)) for p in files}
            report = analyze(lanes)
        else:
            base = git(ROOT, "rev-parse", "--verify", "--end-of-options", args.base + "^{commit}").strip()
            roots = team_roots(ROOT, args.team) if args.team else {"当前候选": ROOT}
            lanes, revisions = {}, {}
            for name, root in roots.items():
                lanes[name], revisions[name] = paths_at(root, base, args.committed)
            report = dict(analyze(lanes), base=base, revisions=revisions)
        if args.peers:
            peers = json.loads(args.peers.read_text(encoding="utf-8"))
            report.update(compare_prs(set.union(*lanes.values()), peers, args.current_pr))
    except (OSError, KeyError, TypeError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(f"无法完整读取差异，请核查基线和工作树。{exc}")
    if args.json:
        print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    elif args.summary:
        print("### 变更与关联回归\n\n<pre>" + escape(display(report)) + "</pre>")
    else:
        print(display(report))


if __name__ == "__main__":
    main()
