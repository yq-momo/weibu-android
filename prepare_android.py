"""Prepare or read-only check the Android source mirror."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from modules.page_assets import render_page
from modules.seed_guard import require_empty_seed, require_seed_digest

ANDROID_MAIN = Path("android/app/src/main")


@dataclass(frozen=True)
class MirrorReport:
    expected: tuple[str, ...]
    missing: tuple[str, ...]
    different: tuple[str, ...]
    stale_python: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not (self.missing or self.different or self.stale_python)


def _expected_files(root: Path) -> dict[Path, bytes]:
    """One mapping defines all source bytes and their Android destinations."""
    modules = root / "modules"
    python = ANDROID_MAIN / "python"
    assets = ANDROID_MAIN / "assets"
    return {
        **{python / p.name: p.read_bytes() for p in sorted(modules.glob("*.py"))},
        python / "server.py": (root / "server.py").read_bytes(),
        assets / "index.html": render_page(root),
        assets / "weibu-seed.sqlite": (root / "weibu-v0.10.sqlite").read_bytes(),
        assets / "release-channel.json": (root / "release-channel.json").read_bytes(),
    }


def _names(root: Path, paths: list[Path] | tuple[Path, ...]) -> tuple[str, ...]:
    names = (
        (p.relative_to(root) if p.is_absolute() else p).as_posix() for p in paths
    )
    return tuple(sorted(names))


def validate_android(
    root: Path | str | None = None, *, include_release_channel: bool = True
) -> MirrorReport:
    """Read-only byte comparison; extra direct mirror .py files are retained candidates."""
    root = Path(root or Path(__file__).resolve().parent).resolve()
    expected = _expected_files(root)
    require_seed_digest(expected[ANDROID_MAIN / "assets/weibu-seed.sqlite"])
    if not include_release_channel:
        expected.pop(ANDROID_MAIN / "assets/release-channel.json")

    missing, different = [], []
    for relative, contents in expected.items():
        destination = root / relative
        if not destination.is_file():
            missing.append(relative)
        elif destination.read_bytes() != contents:
            different.append(relative)

    python = root / ANDROID_MAIN / "python"
    managed = set(expected)
    stale = [
        p.relative_to(root)
        for p in python.glob("*.py")
        if p.is_file() and p.relative_to(root) not in managed
    ]
    return MirrorReport(
        _names(root, list(expected)),
        _names(root, missing),
        _names(root, different),
        _names(root, stale),
    )


def prepare_android(root: Path | str | None = None) -> MirrorReport:
    """Write controlled files only; leave all other files untouched."""
    root = Path(root or Path(__file__).resolve().parent).resolve()
    expected = _expected_files(root)
    # Validate the exact bytes about to ship, before writing any mirror file.
    with TemporaryDirectory() as tmp:
        seed = Path(tmp) / "seed.sqlite"
        seed.write_bytes(expected[ANDROID_MAIN / "assets/weibu-seed.sqlite"])
        require_empty_seed(seed)
    for relative, contents in expected.items():
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(contents)
    return validate_android(root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    args = parser.parse_args(argv)
    report = validate_android() if args.check else prepare_android()
    print(
        f"Android mirror: {len(report.expected)} controlled files; "
        f"{len(report.missing)} missing, {len(report.different)} different, "
        f"{len(report.stale_python)} stale .py candidate(s)."
    )
    categories = (
        ("Missing", report.missing),
        ("Different", report.different),
        ("Stale .py (retained)", report.stale_python),
    )
    for label, paths in categories:
        for path in paths:
            print(f"  {label}: {path}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
