"""Export Playwright evidence without persisting a loopback session in the artifact."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


def export_trace(tracing, path: Path, token: str) -> None:
    # The Playwright original, even from a failed test, stays outside the upload tree.
    with TemporaryDirectory() as td:
        raw = Path(td) / "raw.zip"
        tracing.stop(path=str(raw))
        with ZipFile(raw) as source:
            files = {name: source.read(name) for name in source.namelist()}
    secret = token.encode()
    replacement = b"REDACTED".ljust(len(secret), b"_")
    stacks = json.loads(files["trace.stacks"])
    stacks["files"] = [name.replace("\\", "/").rsplit("/", 1)[-1] for name in stacks["files"]]
    files["trace.stacks"] = json.dumps(stacks).encode()
    # Resource keys in Playwright use SHA-1. Keep references to rewritten HTML valid.
    for name in list(files):
        content = files[name]
        if secret not in content:
            continue
        content = content.replace(secret, replacement)
        if name.startswith("resources/"):
            new_name = "resources/" + hashlib.sha1(content).hexdigest() + Path(name).suffix
            del files[name]
            for log in ("trace.trace", "trace.network"):
                files[log] = files[log].replace(Path(name).name.encode(), Path(new_name).name.encode())
            name = new_name
        files[name] = content
    first, rest = files["trace.trace"].split(b"\n", 1)
    options = json.loads(first)
    if "recordVideo" in options["options"]:
        options["options"]["recordVideo"]["dir"] = "video"
    files["trace.trace"] = json.dumps(options).encode() + b"\n" + rest
    if any(secret in body for body in files.values()):
        raise ValueError("Trace still contains the disposable session")
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=3) as target:
        for name, content in files.items():
            target.writestr(name, content)
