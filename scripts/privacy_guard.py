"""Repository-only privacy guard. Never print file contents or potentially identifying paths."""
import argparse, collections, pathlib, sqlite3, subprocess, tempfile

SEEDS = {"weibu-v0.10.sqlite", "android/app/src/main/assets/weibu-seed.sqlite"}
DB_EXT = {".db", ".sqlite", ".sqlite3"}
KEY_EXT = {".jks", ".keystore", ".pem", ".p12", ".pfx", ".key"}
ARCHIVE_EXT = {".apk", ".aab", ".zip", ".7z", ".rar"}
ALLOWED_TABLES = {"general_rules", "app_state", "sqlite_sequence"}

def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)

def path_issue(path):
    p = pathlib.PurePosixPath(path.lower())
    name = p.name
    if p.suffix in KEY_EXT or name in {"id_rsa", "id_ed25519", "model-config.json", "local.properties", "key.properties", "keystore.properties"}:
        return "credential-file"
    if name == ".env" or name.startswith(".env.") and name not in {".env.example", ".env.template", ".env.sample"}:
        return "credential-file"
    if name.endswith(("-wal", "-shm", "-journal")) and any(x in name for x in DB_EXT):
        return "database-sidecar"
    if p.suffix in DB_EXT and path not in SEEDS:
        return "unapproved-database"
    if p.suffix in ARCHIVE_EXT:
        return "unapproved-archive"
    return None

def clean_seed(blob):
    try:
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "seed.sqlite"
            p.write_bytes(blob)
            with sqlite3.connect(p.as_uri() + "?mode=ro&immutable=1", uri=True) as c:
                tables = {x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                for table in tables - ALLOWED_TABLES:
                    quoted = '"' + table.replace('"', '""') + '"'
                    if c.execute("SELECT 1 FROM " + quoted + " LIMIT 1").fetchone():
                        return False
                return (c.execute("SELECT revision,target_intensity,timezone FROM app_state WHERE id=1").fetchone() == (0,None,None)
                        and c.execute("SELECT count(*) FROM app_state").fetchone()[0] == 1)
    except (sqlite3.Error, OSError):
        return False

def entries(ref):
    for row in git("ls-tree", "-r", "-z", "--full-tree", ref).split(b"\0"):
        if not row:
            continue
        meta, path = row.split(b"\t", 1)
        mode, kind, oid = meta.decode("ascii").split()
        if kind == "blob":
            yield oid, path.decode("utf-8", "surrogateescape")

def inspect(history=False):
    refs = git("rev-list", "--all").decode("ascii").splitlines() if history else ["HEAD"]
    if not refs:
        raise RuntimeError("no commits available for audit")
    seen = set()
    checked = {}
    findings = collections.Counter()
    for ref in refs:
        for oid, path in entries(ref):
            if (oid,path) in seen:
                continue
            seen.add((oid,path))
            issue = path_issue(path)
            if issue:
                findings[issue] += 1
            elif path in SEEDS:
                if oid not in checked:
                    checked[oid] = clean_seed(git("cat-file", "blob", oid))
                if not checked[oid]:
                    findings["seed-not-empty-or-incompatible"] += 1
    print("Repository audit: commits=%d unique_blob_paths=%d seed_blobs=%d" % (len(refs),len(seen),len(checked)))
    for kind,count in sorted(findings.items()):
        print("%s: %d (private review required)" % (kind,count))
    print("PASS" if not findings else "REVIEW REQUIRED")
    return int(bool(findings))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", action="store_true")
    raise SystemExit(inspect(parser.parse_args().history))
