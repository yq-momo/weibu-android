import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.release.release_version import plan


BASE = "1" * 40
SHA8 = "8" * 40
SHA9 = "9" * 40


def annotated(code, target, tag_object):
    name = f"weibu-android-v{code}"
    return f"{tag_object} refs/tags/{name}\n{target} refs/tags/{name}^{{}}\n"


class ReleaseVersionTests(unittest.TestCase):
    def test_next_code_exceeds_gradle_baseline_and_all_tags(self):
        tags = annotated(8, SHA8, "a" * 40) + annotated(12, SHA9, "b" * 40)
        result = plan(BASE, 7, tags)
        self.assertEqual((result.version_code, result.tag, result.existing), (13, "weibu-android-v13", False))

    def test_retry_same_latest_sha_reuses_annotated_tag(self):
        result = plan(SHA9, 7, annotated(9, SHA9, "b" * 40))
        self.assertEqual((result.version_code, result.tag, result.existing), (9, "weibu-android-v9", True))

    def test_old_retry_cannot_reuse_a_lower_version(self):
        tags = annotated(8, SHA8, "a" * 40) + annotated(9, SHA9, "b" * 40)
        with self.assertRaisesRegex(ValueError, "below the latest"):
            plan(SHA8, 7, tags)

    def test_lightweight_tags_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "annotated"):
            plan(BASE, 7, f"{SHA8} refs/tags/weibu-android-v8\n")

    def test_bad_tag_sha_and_duplicate_target_fail_closed(self):
        with self.assertRaises(ValueError):
            plan(BASE, 7, "not-a-sha refs/tags/weibu-android-v8\n")
        with self.assertRaisesRegex(ValueError, "one source commit"):
            plan(BASE, 7, annotated(8, SHA8, "a" * 40) + annotated(9, SHA8, "b" * 40))

    def test_version_code_exhaustion_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "exhausted"):
            plan(BASE, 2_100_000_000, "")


if __name__ == "__main__":
    unittest.main()
