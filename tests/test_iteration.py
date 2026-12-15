"""Exercise the same read-only inspection on proposed, in-progress and merged paths."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import iteration


class IterationTests(unittest.TestCase):
    def test_wave_one_overlap_and_derived_files(self):
        gateway, server = "modules/gateway.py", "server.py"
        mirror = "android/app/src/main/python/gateway.py"
        lanes = {"T": {gateway, mirror, server}, "R1": {gateway, mirror, "modules/week_reads.py"},
                 "R2": {gateway, mirror}, "F1": {server, "modules/page_assets.py"}}
        report = iteration.analyze(lanes)
        self.assertEqual(report["shared"], {gateway: ["R1", "R2", "T"], server: ["F1", "T"]})
        self.assertEqual(report["independent"]["R1"], ["modules/week_reads.py"])
        self.assertEqual(report["generated_count"], 1)
        self.assertEqual(report["mirror_without_source"], [])
        self.assertTrue(report["prepare_android"])
        self.assertIn("WB-R1-01", report["cases"])

    def test_mirror_only_and_disjoint_work(self):
        page = "android/app/src/main/assets/index.html"
        report = iteration.analyze({"A": {page}, "B": {"design/INDEX.md"}})
        self.assertEqual(report["mirror_without_source"], [page])
        self.assertFalse(report["shared"])
        self.assertFalse(iteration.analyze({"docs": {"README.md"}})["prepare_android"])
        self.assertFalse(iteration.analyze({"ui": {page, "modules/chat_queue_ui.js"}})["mirror_without_source"])

    def test_ui_fragments_and_artwork_are_page_inputs(self):
        page = "android/app/src/main/assets/index.html"
        for source in ("frontend/views/today.js", "frontend/styles/base.css",
                       "frontend/assets/old.webp", "frontend/assets/display.ttf",
                       "frontend/assets/body.woff2"):
            with self.subTest(source=source):
                report = iteration.analyze({"ui": {source}})
                self.assertTrue(report["prepare_android"])
                self.assertEqual(report["cases"], iteration.cases({"frontend/index.html"}))
                combined = iteration.analyze({"ui": {source, page}})
                self.assertFalse(combined["mirror_without_source"])
        self.assertFalse(iteration.touches_page({"frontend/assets/README.md"}))

    def test_offline_preview_inputs_recall_isolation_without_false_mirrors(self):
        for source in ("preview/preview_runtime.py", "preview/week.py", "tools/preview_local.py",
                       "tests/weekday_fixture.py", "tests/preview_fixtures.py", "modules/seed_guard.py"):
            with self.subTest(source=source):
                report = iteration.analyze({"preview": {source}})
                self.assertIn("WB-PREVIEW-007", report["cases"])
                self.assertEqual(report["prepare_android"], source == "modules/seed_guard.py")

    def test_pr_list_excludes_self_and_marks_incomplete_input(self):
        paths = {"design/DEV_PREVIEW.md", "android/app/src/main/python/gateway.py"}
        entries = [{"number": n, "files": [{"path": p} for p in paths],
                    "changedFiles": 2 if n != 17 else 3, "headRefOid": "a" * 40} for n in [16, 17]]
        result = iteration.compare_prs(paths, entries, current=16)
        self.assertEqual(list(result["peers"]), ["17"])
        self.assertEqual(result["peers"]["17"]["paths"], ["design/DEV_PREVIEW.md"])
        self.assertEqual(result["partial"], [17])

    def test_local_worktree_and_changed_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            def git(*args):
                return iteration.git(root, *args).strip()
            git("init", "-q", "-b", "main")
            git("config", "user.name", "fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("commit", "-q", "--allow-empty", "-m", "start")
            branch = root / "team tree"
            git("worktree", "add", "-q", "-b", "team/one/review", str(branch))
            git("commit", "-q", "--allow-empty", "-m", "base moved")
            (branch / "staged file").write_text("synthetic")
            iteration.git(branch, "add", "staged file")
            (branch / "新文件.md").write_text("synthetic")
            base = git("rev-parse", "HEAD")
            self.assertEqual(iteration.team_roots(root, "one"), {"review": branch})
            paths, state = iteration.paths_at(branch, base)
            self.assertEqual(paths, {"staged file", "新文件.md"})
            self.assertTrue(state["behind_base"])
            self.assertFalse(iteration.paths_at(branch, base, committed=True)[0])
            with self.assertRaises(ValueError):
                iteration.team_roots(root, "two")

    def test_cli_json_and_untrusted_path_in_summary(self):
        path = "notes/<img>\nforged-line\x1b.md"
        args = [sys.executable, str(ROOT / "tools/iteration.py"), "--lane", "a", path, "--lane", "b", path]
        report = json.loads(subprocess.check_output(args + ["--json"]))
        self.assertEqual(report["shared"], {path: ["a", "b"]})
        output = subprocess.check_output(args + ["--summary"], text=True)
        self.assertIn("&lt;img&gt;", output)
        self.assertNotIn("<img>", output)
        self.assertNotIn("\nforged-line", output)
        self.assertNotIn("\x1b", output)
        invalid = subprocess.run(args + ["--lane", "a", "other"], capture_output=True)
        self.assertNotEqual(invalid.returncode, 0)
