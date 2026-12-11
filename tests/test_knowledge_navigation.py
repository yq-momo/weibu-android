"""Guard the small, explicitly maintained AI knowledge navigation surface."""
import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
ROUTES = (
    ROOT / "AGENTS.md",
    ROOT / "design/INDEX.md",
    ROOT / "design/KNOWLEDGE_GOVERNANCE.md",
)
# Navigation pages use simple inline Markdown links with no whitespace in paths.
LINKS = re.compile(r"\[[^\]\n]+\]\(([^)\s]+)\)")


class KnowledgeNavigationTest(unittest.TestCase):
    def test_core_entry_points_to_map(self):
        self.assertIn(
            "design/INDEX.md",
            LINKS.findall(ROUTES[0].read_text(encoding="utf-8")),
        )

    def test_navigation_local_targets_exist(self):
        for doc in ROUTES:
            for link in LINKS.findall(doc.read_text(encoding="utf-8")):
                parsed = urlsplit(link)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                target = (doc.parent / unquote(parsed.path)).resolve()
                with self.subTest(doc=str(doc.relative_to(ROOT)), link=link):
                    self.assertTrue(target.is_relative_to(ROOT), link)
                    self.assertTrue(target.exists(), f"Missing target: {target}")


if __name__ == "__main__":
    unittest.main()
