#!/usr/bin/env python3
"""Create one isolated Git worktree per team role."""
import argparse
import os
import subprocess
import sys
from pathlib import Path


def run_git(repo, *args, check=True):
    result = subprocess.run(
        ["git", "-C", str(repo), *map(str, args)], text=True, capture_output=True
    )
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or f"git {args[0]} failed")
    return result


def main(argv=None, *, cwd=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic", help="主题名（作为分支名的一段）")
    parser.add_argument("roles", nargs="+", help="每个独立工作的角色名")
    parser.add_argument("--base", default="origin/main", help="共同基线，默认 origin/main")
    parser.add_argument("--root", type=Path, help="worktree 父目录，默认仓库旁的 <仓库名>-worktrees")
    args = parser.parse_args(argv)

    try:
        start = Path(cwd or Path.cwd()).resolve()
        repo = Path(run_git(start, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
        base = run_git(repo, "rev-parse", "--verify", "--end-of-options",
                       f"{args.base}^{{commit}}").stdout.strip()
        root = args.root.expanduser() if args.root else repo.parent / f"{repo.name}-worktrees"
        if not root.is_absolute():
            root = start / root
        root = root.resolve()
        if root == repo or repo in root.parents:
            raise ValueError("--root 必须在当前仓库工作树之外")
        if os.path.lexists(root) and not root.is_dir():
            raise ValueError(f"worktree 根路径不是目录：{root}")

        plan, seen = [], set()
        for role in args.roles:
            branch = f"team/{args.topic}/{role}"
            if "/" in args.topic or "\\" in args.topic or "/" in role or "\\" in role:
                raise ValueError(f"主题和角色名必须是单一路径段：{branch}")
            if branch in seen:
                raise ValueError(f"重复的分支名：{branch}")
            seen.add(branch)
            if run_git(repo, "check-ref-format", f"refs/heads/{branch}", check=False).returncode:
                raise ValueError(f"非法分支名：{branch}")
            path = root / args.topic / role
            if (path.parent.is_symlink() or path.parent.resolve() != path.parent
                    or (path.parent.exists() and not path.parent.is_dir())):
                raise ValueError(f"主题目录不能为符号链接或文件：{path.parent}")
            if os.path.lexists(path):
                raise ValueError(f"worktree 路径已存在：{path}")
            ref = run_git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
            if ref.returncode == 0:
                raise ValueError(f"分支已存在：{branch}")
            if ref.returncode != 1:
                raise RuntimeError(ref.stderr.strip() or f"无法检查分支：{branch}")
            plan.append((branch, path))
        if len({str(path) for _, path in plan}) != len(plan):
            raise ValueError("多个角色解析到了同一个 worktree 路径")

        print(f"Base commit: {base}")
        created = []
        for branch, path in plan:
            path.parent.mkdir(parents=True, exist_ok=True)
            run_git(repo, "worktree", "add", "--no-track", "-b", branch, path, base)
            created.append((branch, path))
            print(f"{branch}\t{path}")
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        if "created" in locals() and created:
            print("Partial setup was kept; no worktree or branch was removed.", file=sys.stderr)
            for branch, path in created:
                print(f"  {branch}\t{path}", file=sys.stderr)
            print(f"Inspect with: git -C {repo} worktree list", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
