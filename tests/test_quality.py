"""Counterexamples for test routing, CI identity and accepted evidence."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import evidence, quality, quality_plan
from trace_evidence import export_trace


class SelectionTests(unittest.TestCase):
    def test_cross_layer_routing_independent_of_regression_index(self):
        examples = {
            "frontend/views/permissions.js": {"test_permissions_rc6", "browser_permissions_rc6",
                                              "test_chat_writer_boundary", "http-320x640"},
            "tools/preview_sync.py": {"test_preview_sync"},
            "tools/db_snapshot.py": {"test_recovery"},
            "modules/business.py": {"adversarial_crash", "test_recovery", "test_read_consistency"},
            "android/app/src/main/java/com/weibu/local/MainActivity.java": {"test_android_startup"},
            ".github/workflows/android.yml": {"test_quality", "test_preview_infrastructure"},
            "android/app/src/main/python/chat_queue.py": {"browser_chat_queue"},
            "tests/test_model_switch.py": {"test_model_switch"},
        }
        for path, required in examples.items():
            with self.subTest(path=path):
                self.assertLessEqual(required, set(quality_plan.plan({path})["checks"]))

    def test_synchronized_page_output_is_not_a_second_independent_change(self):
        files = {"frontend/views/permissions.js"}
        mirror = "android/app/src/main/assets/index.html"
        self.assertEqual(quality_plan.plan(files | {mirror}), quality_plan.plan(files))
        orphan = quality_plan.plan({mirror})
        self.assertEqual(orphan["unpaired_mirrors"], [mirror])
        self.assertIn("test_android_mirror", orphan["checks"])
        pair = {mirror, "android/app/src/main/python/page_assets.py"}
        self.assertEqual(quality_plan.plan(pair)["unpaired_mirrors"], sorted(pair))

    def test_unknown_changes_expand_and_additions_never_remove_checks(self):
        for paths in (set(), {"new-build-input"}, {"tests/test_removed.py", "README.md"}):
            self.assertEqual(set(quality_plan.plan(paths)["checks"]), quality_plan.full_checks())
        simple = {"tools/preview_sync.py"}
        before = set(quality_plan.plan(simple)["checks"])
        self.assertFalse(any(c.startswith("browser_") for c in before))
        self.assertEqual(set(quality_plan.plan(simple, ["browser_week"])["checks"]),
                         before | {"browser_week"})
        with self.assertRaisesRegex(ValueError, "missing checks"):
            quality_plan.plan(simple, ["browser_nonexistent"])

    def test_optimized_python_and_filtering_full_are_rejected(self):
        for args in (["-O", "tools/quality.py", "plan", "--paths", "README.md"],
                     ["tools/quality.py", "full", "--paths", "README.md"]):
            result = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
        for area, names in quality_plan.AREAS.items():
            with self.subTest(area=area):
                self.assertFalse(set(names.split()) - quality_plan.full_checks())


class ProofTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def test_pr_identity_must_include_the_tested_merge_parents_in_order(self):
        events = {"GITHUB_SHA": "merge", "GITHUB_EVENT_NAME": "pull_request",
                  "WEIBU_PR_BASE": "main", "WEIBU_PR_HEAD": "tip"}
        source = {"commit": "merge", "parents": ["main", "tip"]}
        self.assertEqual(evidence.context(source, events)["event"], "pull_request")
        for change in ({"commit": "tip"}, {"parents": ["tip", "main"]}, {"parents": ["main"]}):
            with self.assertRaises(ValueError):
                evidence.context({**source, **change}, events)

    def test_skip_zero_missing_and_duplicate_tests_are_not_success(self):
        result = dict(ok=True, passed=["test_x.Test.test_one"], discovered=1, skipped={})
        self.assertEqual(evidence.check_units(result, {"test_x"}, "linux"), 1)
        for change in (dict(ok=False), dict(passed=[], discovered=0), dict(discovered=2),
                       dict(passed=result["passed"] * 2, discovered=2),
                       dict(passed=["test_y.Test.test_two"]),
                       dict(skipped={evidence.WINDOWS_SKIP: "ignored"}, discovered=2)):
            with self.assertRaises(ValueError):
                evidence.check_units({**result, **change}, {"test_x"}, "linux")

    def test_one_green_line_cannot_hide_omitted_browser_checks(self):
        with self.assertRaisesRegex(ValueError, "checkpoints"):
            evidence.check_browser("browser_chat_queue", "PASS one line\n")
        with self.assertRaisesRegex(ValueError, "viewport"):
            evidence.check_browser("browser_week", "Chromium 1 / 320x640 / HTTP preview\nPASS")

    def test_fault_receipts_cannot_be_missing_or_duplicated(self):
        results = [dict(case=f"A{i:02}-sample", status="PASS") for i in range(1, 12)]
        def check(cases):
            evidence.write(self.out / "results.json", {"results": cases})
            evidence.check_faults(self.out, "adversarial_recovery")

        check(results)
        for altered in ([], results[:-1], results + results[:1],
                        results[:-1] + [{"case": "A11-sample", "status": "ERROR"}]):
            with self.assertRaises(ValueError):
                check(altered)

    def test_reject_stale_run_tampered_evidence_or_missing_stage(self):
        source = {"commit": "sha", "run": "42", "attempt": "2"}
        evidence.write(self.out / "health.json", {"errors": []})
        (self.out / "summary.md").write_text("metadata")
        report = {"source": source, "schema": 1, "mode": "full", "stages": {},
                  "files": evidence.manifest(self.out)}
        evidence.write(self.out / "report.json", report)
        for expected, run, message in (({"commit": "old"}, None, "source mismatch"),
                                       (source, ("42", "1"), "Wrong CI"),
                                       (source, None, "stages")):
            with self.assertRaisesRegex(ValueError, message):
                evidence.verify(self.out, expected, expected_run=run)
        evidence.write(self.out / "health.json", {"errors": ["tamper"]})
        with self.assertRaisesRegex(ValueError, "modified"):
            evidence.verify(self.out, source)
        evidence.write(self.out / "report.json", {**report, "mode": "quick"})
        with self.assertRaisesRegex(ValueError, "Full evidence"):
            evidence.verify(self.out, source)

    def test_failed_worker_returns_real_failure_and_scrubs_url(self):
        with patch("builtins.print"):
            result = quality.run_stage("worker", ["-c", "print('session=demo_token'); raise SystemExit(42)"],
                                       self.out, os.environ.copy())
        self.assertEqual(result["exit"], 42)
        self.assertNotIn("demo_token", (self.out / "worker.log").read_text())

    def test_trace_export_removes_session_and_keeps_resource_keys_valid(self):
        secret = "fixture-session-do-not-publish"
        class Trace:
            def stop(self, path):
                with ZipFile(path, "w") as z:
                    z.writestr("resources/before.html", f"<body>{secret}</body>")
                    z.writestr("trace.trace", '{"options":{"recordVideo":{"dir":"/private"}}}\n')
                    z.writestr("trace.stacks", '{"files":["/private/test.py"]}')
                    z.writestr("trace.network", json.dumps({"url": "?session=" + secret,
                                                            "_sha1": "before.html"}))

        path = self.out / "trace.zip"
        export_trace(Trace(), path, secret)
        with ZipFile(path) as z:
            content = b"".join(z.read(n) for n in z.namelist())
            self.assertNotIn(secret.encode(), content)
            self.assertNotIn(b"/private", content)
            self.assertIn(b"REDACTED", z.read("resources/" + json.loads(z.read("trace.network"))["_sha1"]))


if __name__ == "__main__":
    unittest.main()
