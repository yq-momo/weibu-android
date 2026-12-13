"""Focused fixtures for the read-only engineering health checks."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.health import RUNTIME_DOCS, imports, inspect


class HealthTests(unittest.TestCase):
    def workspace(self, root):
        for directory in ("modules", "tests", "tools", "preview", "design"):
            (root / directory).mkdir(parents=True, exist_ok=True)
        (root / "server.py").write_text("from modules import core\n", encoding="utf-8")
        (root / "modules/core.py").write_text("def value(): return 1\n", encoding="utf-8")
        (root / "tests/case.py").write_text("", encoding="utf-8")
        (root / "tests/REGRESSIONS.md").write_text(
            "| ID | Scenario | Entry |\n| WB-001 | fixture | `tests/case.py` |\n", encoding="utf-8")
        for name in RUNTIME_DOCS:
            (root / name).write_text("[route](route.md#route)\n" if name.startswith("design/")
                                    else "[route](design/route.md#route)\n", encoding="utf-8")
        (root / "design/route.md").write_text("## Route\n", encoding="utf-8")

    def test_android_pip_dependency_and_build_changes_are_visible(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.workspace(root)
            (root / "modules/core.py").write_text("import fictional_provider\n")
            app = root / "android/app/build.gradle"
            app.parent.mkdir(parents=True)
            app.write_text("pip { install 'fictional-provider==1' }")
            report = inspect(root, [app])
            self.assertFalse(report["errors"])
            self.assertFalse(report["undeclared_imports"])
            self.assertTrue(any("build.gradle" in line for line in report["review"]))

    def test_ast_imports_cover_nested_relative_and_module_import_forms(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "imports.py"
            path.write_text(
                "import json, os.path as path\n"
                "from modules import alpha as a, beta\n"
                "from modules.api import Client, Other\n"
                "from .service import now, Conflict\n"
                "def outer():\n    import sys, pathlib\n"
                "    def inner():\n        from . import nested, helper as h\n",
                encoding="utf-8")
            actual = imports(path)
        self.assertTrue({"json", "os.path", "modules", "modules.alpha", "modules.beta",
                         "modules.api", ".service", ".", ".nested", ".helper",
                         "sys", "pathlib"} <= actual)

    def test_clean_workspace_and_changed_shared_module_are_reviewable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.workspace(root)
            for name in ("a", "b", "c"):
                (root / f"modules/{name}.py").write_text("from modules.core import value\n", encoding="utf-8")
            result = inspect(root, ["modules/deleted.py", "modules/core.py"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["undeclared_imports"], [])
        self.assertEqual(result["regression_cases"], 1)
        self.assertTrue(any("高引用" in item for item in result["review"]))

    def test_forbidden_imports_and_cycles_are_errors_but_external_import_is_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.workspace(root)
            (root / "modules/a.py").write_text(
                "from modules import b\nimport tools.helper\nimport requests\n", encoding="utf-8")
            (root / "modules/b.py").write_text(
                "import modules.a\nfrom tests import fixture\nfrom server import main\n", encoding="utf-8")
            (root / "server.py").write_text("from preview import week\n", encoding="utf-8")
            result = inspect(root, ["modules/a.py", "modules/b.py"])
        errors = "\n".join(result["errors"])
        self.assertIn("导入环", errors)
        self.assertIn("禁止依赖 tools", errors)
        self.assertIn("禁止依赖 tests", errors)
        self.assertIn("禁止依赖 preview", errors)
        self.assertIn("反向依赖 server.py", errors)
        self.assertEqual(result["undeclared_imports"], ["requests"])
        self.assertTrue(any("requests" in item for item in result["review"]))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.workspace(root)
            (root / "requirements.txt").write_text("requests>=2\n", encoding="utf-8")
            (root / "modules/external.py").write_text("import requests\n", encoding="utf-8")
            declared = inspect(root)
        self.assertEqual(declared["undeclared_imports"], [])

    def test_duplicate_regression_and_missing_internal_routes_fail(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.workspace(root)
            (root / "tests/REGRESSIONS.md").write_text(
                "| WB-X | first | `tests/missing.py` |\n| WB-X | second | `tests/case.py` |\n",
                encoding="utf-8")
            (root / "README.md").write_text("[broken](missing.md#nowhere)\n", encoding="utf-8")
            result = inspect(root)
        errors = "\n".join(result["errors"])
        self.assertIn("编号重复 WB-X", errors)
        self.assertIn("脚本不存在: tests/missing.py", errors)
        self.assertIn("内部路由无效", errors)

    def test_large_duplicate_blocks_are_nonblocking_review_hints(self):
        body = "def copied(value):\n" + "".join(f"    result_{i} = value + {i}\n" for i in range(9))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.workspace(root)
            (root / "modules/a.py").write_text(body, encoding="utf-8")
            (root / "modules/b.py").write_text(body, encoding="utf-8")
            result = inspect(root, ["modules/a.py"])
        self.assertEqual(result["errors"], [])
        self.assertTrue(any("同构大函数/类块" in item for item in result["review"]))


if __name__ == "__main__":
    unittest.main()
