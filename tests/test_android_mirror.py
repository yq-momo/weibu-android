"""Regression checks for the Android source mirror preparation and audit."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prepare_android import prepare_android, validate_android


def copy_minimal_package(destination: Path) -> None:
    for filename in (
        "prepare_android.py",
        "server.py",
        "weibu-v0.10.sqlite",
        "release-channel.json",
    ):
        shutil.copyfile(ROOT / filename, destination / filename)
    for directory in ("modules", "frontend"):
        shutil.copytree(ROOT / directory, destination / directory)


class AndroidMirrorTests(unittest.TestCase):
    def test_repository_python_ui_and_seed_mirrors_are_current(self):
        report = validate_android(ROOT, include_release_channel=False)
        self.assertTrue(report.ok, report)
        module_count = len(list((ROOT / "modules").glob("*.py")))
        self.assertEqual(len(report.expected), module_count + 3)
        self.assertIn("android/app/src/main/assets/index.html", report.expected)
        self.assertIn("android/app/src/main/assets/weibu-seed.sqlite", report.expected)

    def test_prepare_and_read_only_check_in_isolated_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "package"
            package.mkdir()
            copy_minimal_package(package)

            prepared = prepare_android(package)
            module_count = len(list((package / "modules").glob("*.py")))
            # Current inventory: every module plus server.py and three assets.
            self.assertEqual(len(prepared.expected), module_count + 4)
            self.assertTrue(prepared.ok, prepared)

            android_python = package / "android/app/src/main/python"
            android_assets = package / "android/app/src/main/assets"
            before_check = {
                path.relative_to(package): path.read_bytes()
                for path in (package / "android/app/src/main").rglob("*")
                if path.is_file()
            }
            check = subprocess.run(
                [sys.executable, str(package / "prepare_android.py"), "--check"],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            after_check = {
                path.relative_to(package): path.read_bytes()
                for path in (package / "android/app/src/main").rglob("*")
                if path.is_file()
            }
            self.assertEqual(after_check, before_check)

            retired = android_python / "retired_module.py"
            retired.write_text("# left by an older mirror\n", encoding="utf-8")
            # Unrelated development artifacts are outside the direct .py inventory.
            developer_file = package / "dev_helper.py"
            developer_file.write_text("# local helper\n", encoding="utf-8")
            readme = android_python / "README.md"
            readme.write_text("local note\n", encoding="utf-8")
            cache_file = android_python / "__pycache__/scratch.py"
            cache_file.parent.mkdir()
            cache_file.write_text("# cache fixture\n", encoding="utf-8")
            pyc_file = cache_file.with_suffix(".pyc")
            pyc_file.write_bytes(b"cache")

            module_names = sorted(path.name for path in (package / "modules").glob("*.py"))
            missing = android_python / module_names[0]
            missing.unlink()
            different = android_python / module_names[-1]
            different.write_bytes(different.read_bytes() + b"\n# drift\n")
            different_ui = android_assets / "index.html"
            different_ui.write_bytes(different_ui.read_bytes() + b"<!-- drift -->")
            different_channel = android_assets / "release-channel.json"
            different_channel.write_bytes(different_channel.read_bytes() + b" ")

            damaged = validate_android(package)
            self.assertIn(missing.relative_to(package).as_posix(), damaged.missing)
            self.assertIn(different.relative_to(package).as_posix(), damaged.different)
            self.assertIn(different_ui.relative_to(package).as_posix(), damaged.different)
            self.assertIn(different_channel.relative_to(package).as_posix(), damaged.different)
            self.assertEqual(
                damaged.stale_python,
                (retired.relative_to(package).as_posix(),),
            )

            check_damaged = subprocess.run(
                [sys.executable, str(package / "prepare_android.py"), "--check"],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(check_damaged.returncode, 1)
            self.assertIn("assets/release-channel.json", check_damaged.stdout)

            repaired = prepare_android(package)
            self.assertFalse(repaired.missing, repaired)
            self.assertFalse(repaired.different, repaired)
            self.assertEqual(repaired.stale_python, damaged.stale_python)
            self.assertTrue(retired.is_file())
            self.assertTrue(developer_file.is_file())
            self.assertTrue(readme.is_file())
            self.assertTrue(cache_file.is_file())
            self.assertTrue(pyc_file.is_file())


if __name__ == "__main__":
    unittest.main()
