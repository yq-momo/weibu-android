import importlib.util
import pathlib
import sqlite3
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("privacy_guard", pathlib.Path(__file__).resolve().parents[1] / "scripts/privacy_guard.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

class PrivacyGuardTests(unittest.TestCase):
    def test_sensitive_paths(self):
        for p in (".env", "a/.env.production", "model-config.json", "signing/release.jks", "test.sqlite-wal", "private.sqlite", "local.properties", "backup.zip"):
            self.assertIsNotNone(g.path_issue(p))
        for p in (*g.SEEDS, ".env.example", "frontend/index.html"):
            self.assertIsNone(g.path_issue(p))
    def test_seed_check(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"test.sqlite"
            with sqlite3.connect(p) as c:
                c.executescript("CREATE TABLE app_state(id,revision,target_intensity,timezone); INSERT INTO app_state VALUES(1,0,NULL,NULL); CREATE TABLE raw_inputs(text);")
            self.assertTrue(g.clean_seed(p.read_bytes()))
            with sqlite3.connect(p) as c:
                c.execute("INSERT INTO raw_inputs VALUES('synthetic test fixture')")
            self.assertFalse(g.clean_seed(p.read_bytes()))
            self.assertFalse(g.clean_seed(b"not sqlite"))
