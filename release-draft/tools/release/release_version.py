#!/usr/bin/env python3
"""Allocate monotonic Android version codes from annotated release tags."""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass

TAG_RE = re.compile(r"^weibu-android-v([1-9][0-9]*)$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
MAX_VERSION_CODE = 2_100_000_000


@dataclass(frozen=True)
class VersionPlan:
    version_code: int
    tag: str
    existing: bool


def parse_tags(text: str) -> dict[str, tuple[int, str]]:
    """Parse annotated tags, including the peeled commit SHA from ls-remote."""
    raw: dict[str, str] = {}
    peeled: dict[str, str] = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 2:
            raise ValueError("malformed ls-remote tag line")
        sha, ref = fields
        prefix = "refs/tags/"
        if not ref.startswith(prefix):
            raise ValueError("unexpected ref in tag listing")
        name = ref[len(prefix):]
        is_peeled = name.endswith("^{}")
        if is_peeled:
            name = name[:-3]
        if not name.startswith("weibu-android-v"):
            continue
        match = TAG_RE.fullmatch(name)
        if not match or not SHA_RE.fullmatch(sha):
            raise ValueError(f"invalid release tag: {name}")
        bucket = peeled if is_peeled else raw
        if name in bucket:
            raise ValueError("duplicate release tag ref")
        bucket[name] = sha
    tags: dict[str, tuple[int, str]] = {}
    seen_sha: dict[str, str] = {}
    for name, direct_sha in raw.items():
        match = TAG_RE.fullmatch(name)
        if not match:
            raise ValueError(f"invalid release tag: {name}")
        code = int(match.group(1))
        if code > MAX_VERSION_CODE:
            raise ValueError("release tag version exceeds Android's limit")
        if name not in peeled:
            raise ValueError("release tags must be annotated and include a peeled commit SHA")
        target_sha = peeled[name]
        if direct_sha == target_sha:
            raise ValueError("release tag does not appear to be annotated")
        if target_sha in seen_sha:
            raise ValueError("multiple release tags point to one source commit")
        tags[name] = (code, target_sha)
        seen_sha[target_sha] = name
    if set(peeled) - set(raw):
        raise ValueError("orphan peeled tag ref")
    return tags


def plan(source_sha: str, base_version_code: int, remote_tags: str) -> VersionPlan:
    if not SHA_RE.fullmatch(source_sha):
        raise ValueError("expected a full 40-character commit SHA")
    if type(base_version_code) is not int or not 0 < base_version_code <= MAX_VERSION_CODE:
        raise ValueError("invalid base versionCode")
    tags = parse_tags(remote_tags)
    matches = [name for name, (_, target) in tags.items() if target == source_sha]
    if len(matches) > 1:
        raise ValueError("one source SHA has multiple release tags")
    if matches:
        tag = matches[0]
        code = tags[tag][0]
        if code < max([base_version_code, *(n for n, _ in tags.values())]):
            raise ValueError("refusing to reuse a version below the latest release tag")
        return VersionPlan(code, tag, True)
    next_code = max([base_version_code, *(n for n, _ in tags.values())]) + 1
    if next_code > MAX_VERSION_CODE:
        raise ValueError("Android versionCode space exhausted")
    return VersionPlan(next_code, f"weibu-android-v{next_code}", False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sha", required=True)
    parser.add_argument("--base-version-code", required=True, type=int)
    args = parser.parse_args()
    import subprocess

    refs = subprocess.run(
        ["git", "ls-remote", "--tags", "origin", "refs/tags/weibu-android-v*"],
        check=True, capture_output=True, text=True,
    ).stdout
    result = plan(args.sha, args.base_version_code, refs)
    print(f"version_code={result.version_code}")
    print(f"tag={result.tag}")
    print(f"existing={'true' if result.existing else 'false'}")


if __name__ == "__main__":
    main()
