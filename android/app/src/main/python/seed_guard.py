"""Shared empty-seed check for disposable previews and Android packaging."""
from hashlib import sha256
import sqlite3
from contextlib import closing
from pathlib import Path


# Reviewed release input. Update only after inspecting a newly generated clean seed.
SEED_SHA256 = '6f2df20523dae9a334e135edc8cfaaf8686100e119920a8cb369acd40e02d1dd'


def require_seed_digest(contents: bytes) -> None:
    """SQL row checks alone cannot detect edited defaults or deleted record bytes."""
    if sha256(contents).hexdigest() != SEED_SHA256:
        raise RuntimeError('Unexpected distribution seed digest')


def require_empty_seed(path: Path) -> None:
    """Inspect a standalone copy before migrations or sample inserts."""
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.resolve().as_uri() + '?immutable=1', uri=True)) as db:
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for (table,) in tables:
            if table in {'general_rules', 'app_state', 'sqlite_sequence'}:
                continue
            quoted = table.replace('"', '""')
            if db.execute(f'SELECT 1 FROM "{quoted}" LIMIT 1').fetchone():
                raise RuntimeError('Nonempty seed rejected: ' + table)
        states = db.execute('SELECT id, revision, target_intensity, timezone FROM app_state').fetchmany(2)
        if states != [(1, 0, None, None)]:
            raise RuntimeError('Nondefault app state rejected')
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or db.execute(
            'PRAGMA foreign_key_check'
        ).fetchone():
            raise RuntimeError('Seed integrity check failed')
    require_seed_digest(path.read_bytes())
