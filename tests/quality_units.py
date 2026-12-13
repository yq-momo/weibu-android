"""Run standard unittest discovery or named modules and record actual test outcomes."""
import json
from pathlib import Path
import sys
import unittest


class Outcomes(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test.id())


def main(output, *modules):
    if not __debug__:
        raise RuntimeError("Tests require Python assertions")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(modules) if modules else loader.discover("tests")
    expected = suite.countTestCases()
    result = unittest.TextTestRunner(verbosity=2, resultclass=Outcomes).run(suite)
    passed = (expected > 0 and expected == result.testsRun and result.wasSuccessful()
              and not result.expectedFailures)
    Path(output).write_text(json.dumps({
        "ok": passed, "discovered": expected, "passed": result.passed,
        "skipped": {case.id(): reason for case, reason in result.skipped},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
