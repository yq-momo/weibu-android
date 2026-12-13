"""Shared empty-seed check for disposable previews and Android packaging."""
import sqlite3
from contextlib import closing
from pathlib import Path


def require_empty_seed(path: Path) -> None:
    """Inspect a standalone copy before migrations or sample inserts."""
    if not path.is_file():
        raise FileNotFoundError(path)
    with closing(sqlite3.connect(path)) as db:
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
