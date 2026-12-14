"""Install additive SQLite changes on a verified copy, while the server lock is held."""
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time


SCHEMA = 10
SNAPSHOT = "before-update.sqlite"
MARKER = "weibu_install_version"


def _existing(path):
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=rw", uri=True, timeout=5)


def _check(db):
    if db.execute("PRAGMA user_version").fetchone() != (SCHEMA,):
        raise ValueError("Unrecognized database version")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or (
            db.execute("PRAGMA foreign_key_check").fetchone() is not None):
        raise ValueError("Database integrity check failed")
    state = db.execute("SELECT id,revision FROM app_state").fetchall()
    if len(state) != 1 or state[0][0] != 1 or type(state[0][1]) is not int or state[0][1] < 0:
        raise ValueError("Invalid application revision")
    return state[0][1]


def _installed(db):
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (MARKER,)).fetchone():
        return None
    rows = db.execute("SELECT id,code FROM weibu_install_version").fetchall()
    if len(rows) != 1 or rows[0][0] != 1 or type(rows[0][1]) is not int or rows[0][1] < 1:
        raise ValueError("Invalid install marker")
    return rows[0][1]


def _copy(source, target):
    deadline = time.monotonic() + 120

    def progress(status, remaining, total):
        if remaining and time.monotonic() > deadline:
            raise TimeoutError("Database snapshot timed out")

    # SQLite includes committed WAL frames. An interrupted destination transaction rolls back.
    source.backup(target, pages=256, progress=progress)


def _archive(source, path):
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as out:
        _copy(source, out)
        if out.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
            raise ValueError("Snapshot is not a standalone database")
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as readonly:
        _check(readonly)
    with path.open("rb+") as handle:
        os.fsync(handle.fileno())


def _ensure_retained(original, after):
    """This generation only adds tables and rows. Never accept a destructive migration."""
    def quoted(name):
        return '"' + name.replace('"', '""') + '"'

    after.execute("ATTACH DATABASE ? AS previous", (str(original),))
    try:
        for name, in after.execute("SELECT name FROM previous.sqlite_schema "
                                   "WHERE type='table' AND name NOT GLOB 'sqlite_*'"):
            table = quoted(name)
            columns = [r[1] for r in after.execute(f"PRAGMA previous.table_info({table})")]
            current = {r[1] for r in after.execute(f"PRAGMA main.table_info({table})")}
            if not current.issuperset(columns):
                raise ValueError("Update removed existing columns")
            checks = [(columns, "")]
            if name == "ai_jobs":
                # init_queue only releases abandoned communication leases on process restart.
                running = "status='running' AND scene='communicate'"
                volatile = {"status", "lease_token", "lease_until", "last_error", "available_at", "updated_at"}
                checks = [(columns, f" WHERE NOT ({running})"),
                          ([c for c in columns if c not in volatile], " WHERE " + running)]
            for retained, where in checks:
                names = ",".join(map(quoted, retained))
                # EXCEPT collapses duplicates. Count every matching row, including NULLs.
                fields = ",".join(f"v{i}" for i in range(len(retained)))
                missing = after.execute(
                    f"WITH inventory({fields},delta) AS ("
                    f"SELECT {names},1 FROM previous.{table}{where} UNION ALL "
                    f"SELECT {names},-1 FROM main.{table}) "
                    f"SELECT 1 FROM inventory GROUP BY {fields} HAVING SUM(delta)>0 LIMIT 1"
                ).fetchone()
                if missing is not None:
                    raise ValueError("Update lost existing records")
    finally:
        after.execute("DETACH DATABASE previous")


def initialize(path, code, setup, *, fresh=False):
    """Run before starting workers. Both the upgrade and the version marker commit together."""
    path = Path(path).resolve(strict=True)
    if type(code) is not int or code <= 0:
        raise ValueError("Invalid application version")
    folder = path.parent / "upgrade"
    snapshot = folder / SNAPSHOT
    with closing(_existing(path)) as live:
        prior = _installed(live)
        if prior == code:
            setup(path)
            return snapshot.is_file()
        if prior is not None and prior > code:
            raise ValueError("A newer version already opened these records")
        revision = _check(live)
        # Only the Java cold-start path that just copied the exact empty seed may opt out.
        if fresh:
            from seed_guard import require_empty_seed
            if prior or snapshot.exists():
                raise ValueError("Unexpected existing upgrade state")
            require_empty_seed(path)
        size = live.execute("PRAGMA page_count").fetchone()[0] * live.execute(
            "PRAGMA page_size").fetchone()[0]
        if shutil.disk_usage(path.parent).free < 3 * size + 4 * 1024 * 1024:
            raise OSError("Not enough space to preserve the original database")
        folder.mkdir(mode=0o700, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder, prefix="staging-") as td:
            work = Path(td) / "candidate.sqlite"
            if not fresh:
                safe = Path(td) / SNAPSHOT
                _archive(live, safe)
                # Never overwrite a recovery journal or a snapshot with active sidecars.
                if any(Path(str(snapshot) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
                    raise ValueError("The previous recovery copy is in use")
                os.replace(safe, snapshot)
                shutil.copyfile(snapshot, work)
            else:
                _archive(live, work)
            setup(work)
            with closing(_existing(work)) as candidate:
                if _check(candidate) != revision:
                    raise ValueError("Unexpected writes during upgrade")
                _ensure_retained(path if fresh else snapshot, candidate)
                with candidate:
                    candidate.execute("CREATE TABLE IF NOT EXISTS weibu_install_version("
                                      "id INTEGER PRIMARY KEY CHECK(id=1), code INTEGER NOT NULL)")
                    candidate.execute("INSERT OR REPLACE INTO weibu_install_version VALUES(1, ?)", (code,))
                if _installed(candidate) != code or _check(candidate) != revision:
                    raise ValueError("Upgrade could not be verified")
                live.execute("PRAGMA synchronous=FULL")
                _copy(candidate, live)
        return snapshot.is_file()
