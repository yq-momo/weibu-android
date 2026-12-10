#!/usr/bin/env python3
"""Fail-closed gate for the exact latest main push acceptance run."""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
ACCEPTANCE_PATH = ".github/workflows/preview-ci.yml"
ACCEPTANCE_JOB = "weibu-quality"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def is_acceptance_path(value: object) -> bool:
    return isinstance(value, str) and value.split("@", 1)[0] == ACCEPTANCE_PATH


def api_get(path: str) -> dict:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GitHub API token unavailable")
    request = urllib.request.Request(
        API + path,
        headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError(f"GitHub API returned HTTP {response.status}")
        return json.load(response)


def validate_claim(event_name: str, event: dict, sha: str, main_sha: str,
                   workflow_path: str, workflow_id: int, latest: dict, jobs: list[dict],
                   manual_sha: str | None = None) -> bool:
    """Validate run provenance and exact-SHA status; return True only for auto-release."""
    if not SHA_RE.fullmatch(sha) or sha != main_sha:
        raise ValueError("tested SHA is not the current main tip")
    if workflow_path != ACCEPTANCE_PATH:
        raise ValueError("acceptance workflow path does not match the reviewed workflow")
    if event_name == "workflow_run":
        run = event.get("workflow_run")
        if not isinstance(run, dict):
            raise ValueError("workflow_run payload missing")
        if (not is_acceptance_path(run.get("path")) or run.get("workflow_id") != workflow_id
                or run.get("event") != "push"
                or run.get("head_branch") != "main" or run.get("head_sha") != sha
                or run.get("conclusion") != "success"):
            raise ValueError("upstream run is not the successful main push acceptance workflow")
        if latest.get("id") != run.get("id") or latest.get("run_attempt") != run.get("run_attempt"):
            raise ValueError("trigger is not the latest acceptance run for this SHA")
    elif event_name == "workflow_dispatch":
        if manual_sha != sha:
            raise ValueError("manual verification SHA does not match its input")
    else:
        raise ValueError("unsupported trigger")
    if (latest.get("head_sha") != sha or latest.get("head_branch") != "main"
            or latest.get("workflow_id") != workflow_id or latest.get("event") != "push"
            or not is_acceptance_path(latest.get("path"))
            or latest.get("status") != "completed" or latest.get("conclusion") != "success"):
        raise ValueError("latest exact-SHA acceptance run is not a successful main push")
    accepted = [job for job in jobs if job.get("name") == ACCEPTANCE_JOB]
    if (len(accepted) != 1 or accepted[0].get("status") != "completed"
            or accepted[0].get("conclusion") != "success"):
        raise ValueError("weibu-quality job did not pass on this exact SHA")
    return event_name == "workflow_run"


def gate(event: dict, repository: str, manual_sha: str | None = None) -> tuple[str, bool]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("invalid repository identity")
    event_name = os.environ.get("GITHUB_EVENT_NAME", "")
    run = event.get("workflow_run") if event_name == "workflow_run" else None
    if event_name == "workflow_run":
        if not isinstance(run, dict):
            raise ValueError("workflow_run payload missing")
        sha = run.get("head_sha")
    elif event_name == "workflow_dispatch":
        sha = manual_sha
    else:
        raise ValueError("unsupported trigger")
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        raise ValueError("full source SHA required")

    owner, repo = repository.split("/", 1)
    prefix = f"/repos/{owner}/{repo}"
    ref = api_get(prefix + "/git/ref/heads/main")
    main_sha = ref.get("object", {}).get("sha")

    workflow = api_get(prefix + "/actions/workflows/preview-ci.yml")
    if workflow.get("path") != ACCEPTANCE_PATH or workflow.get("state") != "active":
        raise ValueError("acceptance workflow path is missing or disabled")
    q = urllib.parse.urlencode({"head_sha": sha, "branch": "main", "event": "push", "per_page": 100})
    response = api_get(f"{prefix}/actions/workflows/{workflow['id']}/runs?{q}")
    runs = [r for r in response.get("workflow_runs", [])
            if r.get("head_sha") == sha and r.get("head_branch") == "main"
            and r.get("workflow_id") == workflow["id"] and r.get("event") == "push"
            and is_acceptance_path(r.get("path"))]
    if not runs:
        raise ValueError("no exact-SHA main push acceptance run found")
    latest = max(runs, key=lambda r: (r.get("run_number", 0), r.get("run_attempt", 0), r.get("updated_at", "")))
    jobs = api_get(f"{prefix}/actions/runs/{latest['id']}/jobs?per_page=100").get("jobs", [])
    release = validate_claim(event_name, event, sha, main_sha, workflow.get("path", ""), workflow["id"], latest, jobs, manual_sha)
    return sha, release


def main() -> None:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    sha, release = gate(event, os.environ["GITHUB_REPOSITORY"], os.environ.get("INPUT_MAIN_SHA"))
    output = Path(os.environ["GITHUB_OUTPUT"])
    with output.open("a", encoding="utf-8") as stream:
        stream.write(f"sha={sha}\nrelease={'true' if release else 'false'}\n")
    print(f"Verified exact current main SHA {sha}; release={str(release).lower()}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as error:
        print(f"Release gate stopped: {error}", file=sys.stderr)
        raise SystemExit(1)
