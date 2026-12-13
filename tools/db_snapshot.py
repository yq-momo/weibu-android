"""Copy an explicitly selected v0.10 SQLite snapshot to a NEW private file. Never replace a database."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.seed_guard import require_seed_digest


def schema(db):
    # Names and column lists alone miss a same-named no-op trigger or changed view.
    return set(db.execute("""
        SELECT type, name, tbl_name, sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'
    """))


def validate(db):
    if db.execute("PRAGMA user_version").fetchone() != (10,):
        raise ValueError("Expected a v0.10 database. No migrations were attempted.")
    if (db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()):
        raise ValueError("SQLite integrity or foreign key check failed")
    states = db.execute("SELECT id, revision FROM app_state").fetchall()
    if (len(states) != 1 or states[0][0] != 1
            or not isinstance(states[0][1], int) or states[0][1] < 0):
        raise ValueError("Unexpected application state")
    seed = (ROOT / "weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(seed)
    with closing(sqlite3.connect(":memory:")) as reference:
        reference.deserialize(seed)
        required, actual = schema(reference), schema(db)
        # Runtime extensions can add tables. Do not accept new write hooks on shipped objects.
        protected = {name.casefold() for kind, name, _, _ in required if kind in ("table", "view")}
        extra_hooks = any(kind == "trigger" and table.casefold() in protected
                          for kind, _, table, _ in actual - required)
        if extra_hooks or not required <= actual:
            raise ValueError("Incomplete or incompatible v0.10 schema")


def require_unused(target):
    if any(os.path.lexists(str(target) + tail) for tail in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Destination or recovery files already exist")


def snapshot(source: Path, target: Path):
    """Use SQLite's online backup, then publish atomically with no clobber."""
    source = source.resolve(strict=True)
    target = target.parent.resolve(strict=True) / target.name
    if target.is_relative_to(ROOT):
        raise ValueError("Store private snapshots outside the source tree")
    if not source.is_file() or target.suffix != ".sqlite":
        raise ValueError("Use an existing database and a new .sqlite destination")
    require_unused(target)
    deadline = time.monotonic() + 60

    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError("No consistent snapshot within 60 seconds")

    with tempfile.TemporaryDirectory(dir=target.parent) as td:
        private = Path(td) / "copy.sqlite"
        private.touch(mode=0o600)
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as reader, \
                closing(sqlite3.connect(private)) as db:
            reader.backup(db, pages=128, progress=progress)
            db.execute("PRAGMA journal_mode=DELETE")
        # Reopen just the file. No WAL or other sidecar may be needed to restore it.
        with closing(sqlite3.connect(private.as_uri() + "?immutable=1", uri=True)) as copy:
            validate(copy)
        require_unused(target)
        os.link(private, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        snapshot(args.source, args.target)
    except (ValueError, RuntimeError, sqlite3.Error, OSError) as exc:
        raise SystemExit(f"Snapshot stopped ({type(exc).__name__}): {exc}") from exc
    print("Verified a new v0.10 snapshot. Keep this unencrypted file private.")
