"""Protect the exact distribution seed, including pages invisible to SELECT."""
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules.seed_guard import require_empty_seed
from prepare_android import prepare_android, validate_android
from test_android_mirror import copy_minimal_package


class SeedIntegrityTests(unittest.TestCase):
    def test_edited_rule_and_deleted_bytes_cannot_be_packaged(self):
        for sql in (
            # Simulate a seed rebuilt outside the business writer, without an audit row.
            "DROP TRIGGER track_general_rules_update; "
            "UPDATE general_rules SET content = 'synthetic marker' WHERE rowid = "
            "(SELECT min(rowid) FROM general_rules)",
            "PRAGMA secure_delete=OFF; CREATE TABLE scratch(text);"
            "INSERT INTO scratch VALUES('synthetic marker'); DELETE FROM scratch;",
        ):
            with self.subTest(sql=sql), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                copy_minimal_package(root)
                prepare_android(root)
                seed = root / 'weibu-v0.10.sqlite'
                mirror = root / 'android/app/src/main/assets/weibu-seed.sqlite'
                before = mirror.read_bytes()
                with closing(sqlite3.connect(seed)) as db, db:
                    db.executescript(sql)
                self.assertIn(b'synthetic marker', seed.read_bytes())
                with self.assertRaisesRegex(RuntimeError, 'seed digest'):
                    require_empty_seed(seed)
                with self.assertRaisesRegex(RuntimeError, 'seed digest'):
                    prepare_android(root)
                self.assertEqual(mirror.read_bytes(), before)
                # Even two identical compromised copies cannot pass --check.
                mirror.write_bytes(seed.read_bytes())
                with self.assertRaisesRegex(RuntimeError, 'seed digest'):
                    validate_android(root)


if __name__ == '__main__':
    unittest.main()
