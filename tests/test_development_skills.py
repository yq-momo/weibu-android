"""Verify the checked-in development skill bundle, not product permissions or merge readiness."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".agents" / "skills"
ITERATE = SKILLS / "weibu-iterate-pr" / "scripts"

def load_helper(name):
    spec = importlib.util.spec_from_file_location(name, ITERATE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class DevelopmentSkillsTests(unittest.TestCase):
    def test_discovery_entries_and_source_lock(self):
        entries = sorted(SKILLS.rglob("SKILL.md"))
        self.assertEqual({p.parent.name for p in entries},
                         {"weibu-systematic-debugging", "weibu-codebase-design", "weibu-iterate-pr"})
        self.assertEqual(len(entries), 3)
        for path in entries:
            self.assertEqual(path.parent.parent, SKILLS)
            front = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
            self.assertIsNotNone(front, path)
            fields = dict(line.split(": ", 1) for line in front.group(1).splitlines())
            self.assertEqual(fields["name"], path.parent.name)
            self.assertRegex(fields["name"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
            self.assertLessEqual(len(fields["name"]), 64)
            self.assertTrue(0 < len(json.loads(fields["description"])) <= 1024)
            self.assertTrue((path.parent / "UPSTREAM.md").is_file())
            self.assertTrue((path.parent / "LICENSE").is_file())

        manifest = json.loads((SKILLS / "sources.json").read_text(encoding="utf-8"))["files"]
        listed = set()
        for entry in manifest:
            path = ROOT / entry["path"]
            self.assertIn(SKILLS, path.resolve().parents)
            self.assertNotIn(path, listed)
            listed.add(path)
            self.assertRegex(entry["commit"], r"^[0-9a-f]{40}$")
            payload = path.read_bytes()
            # Git blob identity, including the object header, not just a text digest.
            blob = hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()
            self.assertEqual(blob, entry["blob"], entry["path"])
        actual = {p for p in SKILLS.rglob("*") if p.is_file()
                  and p.name not in ("SKILL.md", "sources.json") and "__pycache__" not in p.parts}
        self.assertEqual(listed, actual)
        self.assertEqual(len(listed), 21)

    def test_vendored_python_scripts_compile(self):
        for script in sorted(ITERATE.glob("*.py")):
            compile(script.read_bytes(), str(script), "exec")

    def test_openai_inspector_uses_exact_run_from_check(self):
        inspector = load_helper("inspect_pr_checks")
        # Historical real failure, not a live gh call. Sanitized log excerpt from
        # run 48574501009 / job 149251249417, source recorded in DEV_SKILLS_EVIDENCE.
        run_id = "48574501009"
        job_id = "149251249417"
        sha = "b11d68175df5b8bab14bddd7f1c71dd929706b9e"
        url = f"https://github.com/yq-momo/weibu-android/actions/runs/{run_id}/job/{job_id}"
        failure = ("Traceback (most recent call last):\n"
                   "  File \"tests/browser_adaptive_actions_rc8.py\", line 50, in main\n"
                   "playwright._impl._errors.TimeoutError: Page.wait_for_function: Timeout 6500ms exceeded.\n")
        check = {"name": "weibu-quality", "conclusion": "FAILURE", "detailsUrl": url}
        meta = {"headSha": sha, "conclusion": "failure", "event": "push"}
        with patch.object(inspector, "fetch_run_metadata", return_value=meta) as metadata, \
             patch.object(inspector, "fetch_check_log", return_value=(failure, "", "ok")) as logs:
            out = inspector.analyze_check(check, ROOT, 30, 10)
        metadata.assert_called_once_with(run_id, ROOT)
        logs.assert_called_once_with(run_id=run_id, job_id=job_id, repo_root=ROOT)
        self.assertEqual((out["runId"], out["jobId"], out["run"]["headSha"]), (run_id, job_id, sha))
        self.assertIn("Timeout 6500ms", out["logSnippet"])
        # External checks should not cause fetches.
        with patch.object(inspector, "fetch_run_metadata") as metadata:
            out = inspector.analyze_check({"name": "external", "detailsUrl": "https://example.invalid/check"},
                                          ROOT, 30, 10)
        self.assertEqual(out["status"], "external")
        metadata.assert_not_called()

    def test_sentry_monitor_terminal_markers_are_not_authorization(self):
        monitor = load_helper("monitor_pr_checks")
        scenarios = [
            ([{"name":"weibu-quality","bucket":"fail"}], "CHECKS_DONE_WITH_FAILURES"),
            ([{"name":"Review required","bucket":"pending"}], "CHECKS_BLOCKED_BY_REVIEW_GATE"),
            ([{"name":"weibu-quality","bucket":"pass"}], "ALL_CHECKS_PASSED"),
            # Characterize the PINNED upstream's known limitation, NOT our acceptance rule:
            # a canceled check must still be considered unverified by the caller.
            ([{"name":"weibu-quality","bucket":"cancel"}], "ALL_CHECKS_PASSED"),
        ]
        for checks, marker in scenarios:
            with self.subTest(checks=checks):
                out = io.StringIO()
                with patch.object(monitor, "get_pr_info", return_value={"number":10,"isDraft":False}), \
                     patch.object(monitor, "get_checks", return_value=checks), \
                     patch.object(sys, "argv", ["monitor", "--pr", "10"]), \
                     contextlib.redirect_stdout(out):
                    code = monitor.main()
                self.assertEqual(code, 0)
                self.assertEqual(out.getvalue().splitlines()[0], marker)

    def test_sentry_draft_no_checks_stops(self):
        monitor = load_helper("monitor_pr_checks")
        out = io.StringIO()
        with patch.object(monitor, "get_pr_info", return_value={"number":10,"isDraft":True}), \
             patch.object(monitor, "get_checks", return_value=[]), \
             patch.object(monitor.time, "monotonic", side_effect=[0, 181]), \
             patch.object(monitor.time, "sleep"), \
             patch.object(sys, "argv", ["monitor", "--pr", "10"]), contextlib.redirect_stdout(out):
            self.assertEqual(monitor.main(), 0)
        self.assertTrue(out.getvalue().startswith("DRAFT_PR_WITH_NO_CHECKS\n"))

if __name__ == "__main__":
    unittest.main()
