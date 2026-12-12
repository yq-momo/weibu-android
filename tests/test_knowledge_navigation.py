"""Check that the AI knowledge routes resolve without loading the whole knowledge base."""
import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "design/INDEX.md"
GOVERNANCE = ROOT / "design/KNOWLEDGE_GOVERNANCE.md"
PRODUCT_ROUTE = ROOT / "design/product/README.md"
TECHNICAL_ROUTE = ROOT / "design/TECHNICAL_TASKS.md"
CROSS_ROUTE = ROOT / "design/TASK_CONTEXT.md"
DEV_PREVIEW = ROOT / "design/DEV_PREVIEW.md"
SKILLS_INDEX = ROOT / "design/DEV_SKILLS.md"
LINKS = re.compile(r"\[[^\]\n]+\]\(([^)\s]+)\)")

KNOWLEDGE_DOCS = (
    INDEX,
    GOVERNANCE,
    PRODUCT_ROUTE,
    TECHNICAL_ROUTE,
    CROSS_ROUTE,
    SKILLS_INDEX,
    DEV_PREVIEW,
    *sorted((ROOT / "design/product").glob("*.md")),
    *sorted(ROOT.joinpath("design").glob("TECHNICAL_*.md")),
)


class KnowledgeNavigationTest(unittest.TestCase):
    def test_global_index_selects_task_routes_and_skills(self):
        content = INDEX.read_text(encoding="utf-8")
        for target in (
            "product/README.md",
            "TECHNICAL_TASKS.md",
            "TASK_CONTEXT.md",
            "DEV_SKILLS.md",
        ):
            with self.subTest(target=target):
                self.assertIn(target, content)

    def test_specialized_routes_expose_cross_domain_router(self):
        self.assertIn("../TASK_CONTEXT.md", PRODUCT_ROUTE.read_text(encoding="utf-8"))
        self.assertIn("TASK_CONTEXT.md", TECHNICAL_ROUTE.read_text(encoding="utf-8"))

    def test_cross_route_links_point_to_exact_technical_sections(self):
        route = CROSS_ROUTE.read_text(encoding="utf-8")
        expected = {
            "TECHNICAL_ACTION_HISTORY.md": ("ACTION", "HISTORY"),
            "TECHNICAL_ARCHITECTURE.md": ("DATA", "TX"),
            "TECHNICAL_CHAT.md": ("JOB", "ATTEMPT", "REFLECTION"),
            "TECHNICAL_GATEWAY.md": ("AUTH",),
            "TECHNICAL_READS.md": ("WEEK", "SNAPSHOT"),
            "TECHNICAL_PAGE.md": ("PAGE",),
            "TECHNICAL_EVOLUTION.md": ("EVOLUTION", "VERIFY"),
        }
        for filename, sections in expected.items():
            content = (ROOT / "design" / filename).read_text(encoding="utf-8")
            for section in sections:
                with self.subTest(file=filename, section=section):
                    self.assertIn(f"{filename}#{section.lower()}", route)
                    self.assertIn(f"## {section}", content)

    def test_pr_lifecycle_policy_is_linked_from_core_entry(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        policy = DEV_PREVIEW.read_text(encoding="utf-8")
        self.assertIn("PR 管理约定", agents)
        self.assertIn("design/DEV_PREVIEW.md", agents)
        self.assertIn("## PR 生命周期与清理", policy)
        self.assertIn("同一交付目标只保留一个活跃 PR", policy)
        self.assertIn("超过 7 天无更新只触发复查", policy)

    def test_all_knowledge_local_links_resolve(self):
        docs = (ROOT / "AGENTS.md", *KNOWLEDGE_DOCS)
        for doc in docs:
            content = doc.read_text(encoding="utf-8")
            for link in LINKS.findall(content):
                parsed = urlsplit(link)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                target = (doc.parent / unquote(parsed.path)).resolve()
                with self.subTest(doc=str(doc.relative_to(ROOT)), link=link):
                    self.assertTrue(target.is_relative_to(ROOT), link)
                    self.assertTrue(target.exists(), f"Missing target: {target}")


if __name__ == "__main__":
    unittest.main()
