"""Guard the Android 11+ startup ordering before an APK is built."""
from pathlib import Path
import re
import unittest


class AndroidStartupTest(unittest.TestCase):
    def test_decor_installed_before_controller_lookup(self):
        source = (Path(__file__).resolve().parents[1] /
                  "android/app/src/main/java/com/weibu/local/MainActivity.java").read_text(encoding="utf-8")
        start = source.index("void installRoot(")
        method = re.split(r"(?m)^\s*(?:private|public|protected)\s", source[start:], 1)[0]
        content = re.search(r"\bsetContentView\s*\(", method)
        self.assertIsNotNone(content)
        for lookup in re.finditer(r"\.getInsetsController\s*\(", method):
            self.assertLess(content.start(), lookup.start(),
                            "PhoneWindow can dereference a null decor during cold start")
