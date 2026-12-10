import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.release.release_gate import ACCEPTANCE_JOB, ACCEPTANCE_PATH, validate_claim


SHA = "a" * 40
WORKFLOW_ID = 127


def fixture():
    run = {
        "id": 41, "run_attempt": 1, "workflow_id": WORKFLOW_ID, "path": ACCEPTANCE_PATH,
        "event": "push", "head_branch": "main", "head_sha": SHA,
        "status": "completed", "conclusion": "success",
    }
    event = {"workflow_run": copy.deepcopy(run)}
    jobs = [{"name": ACCEPTANCE_JOB, "status": "completed", "conclusion": "success"}]
    return event, run, jobs


class ReleaseGateTests(unittest.TestCase):
    def test_exact_latest_main_push_pass_releases(self):
        event, run, jobs = fixture()
        self.assertTrue(validate_claim("workflow_run", event, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, run, jobs))

    def test_non_main_run_fails(self):
        event, run, jobs = fixture()
        event["workflow_run"]["head_branch"] = "integration/rc8"
        with self.assertRaisesRegex(ValueError, "main push"):
            validate_claim("workflow_run", event, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, run, jobs)

    def test_non_push_run_fails(self):
        event, run, jobs = fixture()
        event["workflow_run"]["event"] = "pull_request"
        with self.assertRaisesRegex(ValueError, "main push"):
            validate_claim("workflow_run", event, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, run, jobs)

    def test_old_main_sha_fails(self):
        event, run, jobs = fixture()
        with self.assertRaisesRegex(ValueError, "current main tip"):
            validate_claim("workflow_run", event, SHA, "b" * 40, ACCEPTANCE_PATH, WORKFLOW_ID, run, jobs)

    def test_older_run_or_attempt_fails(self):
        event, run, jobs = fixture()
        latest = {**run, "id": 42}
        with self.assertRaisesRegex(ValueError, "latest acceptance run"):
            validate_claim("workflow_run", event, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, latest, jobs)
        latest = {**run, "run_attempt": 2}
        with self.assertRaisesRegex(ValueError, "latest acceptance run"):
            validate_claim("workflow_run", event, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, latest, jobs)

    def test_failed_ci_or_failed_required_job_fails(self):
        event, run, jobs = fixture()
        failed = {**run, "conclusion": "failure"}
        with self.assertRaisesRegex(ValueError, "not a successful"):
            validate_claim("workflow_run", event, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, failed, jobs)
        jobs[0]["conclusion"] = "failure"
        with self.assertRaisesRegex(ValueError, "weibu-quality"):
            validate_claim("workflow_run", event, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, run, jobs)

    def test_manual_path_verifies_but_never_releases(self):
        _, run, jobs = fixture()
        self.assertFalse(validate_claim("workflow_dispatch", {}, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, run, jobs, SHA))
        with self.assertRaisesRegex(ValueError, "input"):
            validate_claim("workflow_dispatch", {}, SHA, SHA, ACCEPTANCE_PATH, WORKFLOW_ID, run, jobs, "b" * 40)


if __name__ == "__main__":
    unittest.main()
