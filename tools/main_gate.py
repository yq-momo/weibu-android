"""Authorize only the latest successful push check for the current main tip."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.evidence import identity, require
from tools.preview_sync import SHA_RE, choose_run


def eligible(repo, target, current, runs, expected=None):
    require(target == current and SHA_RE.fullmatch(target), "main moved or invalid SHA")
    run_id, reason = choose_run(runs, target, "main")
    require(run_id is not None, reason)
    chosen, = (r for r in runs if r["id"] == run_id)
    require(chosen["head_repository"]["full_name"] == repo, "Wrong source repository")
    run = (str(run_id), str(chosen["run_attempt"]))
    require(all(part.isdecimal() and int(part) > 0 for part in run), "Invalid run identity")
    if expected:
        require(run == expected, "The triggering check was superseded")
    return run


def current_run(repo, sha, expected=None):
    require(identity()["commit"] == sha, "Wrong checkout")

    def api(path):
        return json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/{path}"], timeout=45))

    response = api(f"actions/workflows/preview-ci.yml/runs?head_sha={sha}&branch=main&event=push&per_page=100")
    require(response["total_count"] == len(response["workflow_runs"]), "Incomplete CI history")
    current = api("git/ref/heads/main")["object"]["sha"]
    return eligible(repo, sha, current, response["workflow_runs"], expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--run", nargs=2, metavar=("ID", "ATTEMPT"))
    args = parser.parse_args()
    run_id, attempt = current_run(os.environ["GITHUB_REPOSITORY"], args.sha,
                                  tuple(args.run) if args.run else None)
    print(f"id={run_id}\nattempt={attempt}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Main acceptance stopped: {exc}") from exc
