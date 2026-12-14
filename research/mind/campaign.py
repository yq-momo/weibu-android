"""Run the frozen synthetic product trials in isolated checkouts, one process per suite.

By default this does no inference. --resume only accepts full-prefix, immutable
trials. A completed failure is evidence and cannot be selectively repeated.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
STORIES = {"weeks", "mirror", "continuity"}
SUITES = ("development", "acceptance", "field", "intervals", "contrast-v2", "continuity", "weeks", "mirror")


def sha(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True, encoding="utf-8").strip()


def manifest(root, suites, live):
    if git(root, "status", "--porcelain", "--untracked-files=all", "--", "server.py", "modules", "weibu-v0.10.sqlite"):
        raise ValueError("Use a clean runtime checkout")
    scripts = ("bench.py", "continuity.py", "luna.py", "campaign.py")
    files = sorted((root/"modules").glob("*.py")) + [root/"server.py"]
    return {"source":git(root, "rev-parse", "HEAD"),"model":"gpt-5.6-luna","effort":"medium",
            "dry":not live,"harness":{s:sha(HERE/s) for s in scripts},
            "runtimeHash":hashlib.sha256(b"".join(
                p.name.encode()+b"\0"+p.read_bytes().replace(b"\r\n",b"\n") for p in files)).hexdigest(),
            "cases":{s:sha(HERE/(s+".json")) for s in suites}}


def checked(path, suite, m, *, partial=False):
    if sha(HERE/(suite+".json")) != m["cases"][suite]:
        raise ValueError("Cases changed")
    cases = json.loads((HERE/(suite+".json")).read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    expected = [c["id"] for c in cases]
    if [r["id"] for r in rows] != (expected[:len(rows)] if partial else expected):
        raise ValueError("Unexpected trial IDs or order")
    for row, case in zip(rows, cases):
        meta = row["meta"]
        if (any(meta[k]!=m[k] for k in ("source","runtimeHash","dry","effort","model"))
                or m["cases"][suite]!=meta["casesHash"]):
            raise ValueError("Inconsistent runtime, corpus or model")
        if suite in STORIES:
            if meta["harness"]!={k:m["harness"][k] for k in ("bench.py","continuity.py","luna.py")}:
                raise ValueError("Inconsistent history runner")
            if [t["say"] for t in case["turns"]]!=[t["input"] for t in row["turns"]]:
                raise ValueError("Invalid trace")
        elif meta["adapter"]!=m["harness"]["luna.py"] or case["text"]!=row["input"]:
            raise ValueError("Inconsistent adapter/user input")
        for turn in row.get("turns",[row]):
            if m["dry"] and turn["calls"]:
                raise ValueError("Unexpected model traffic in a fixture")
            for c in turn["calls"]:
                if (c["model"]!=m["model"] or c["modelProvider"]!="openai"
                        or c["reasoningEffort"]!=m["effort"]):
                    raise ValueError("Unexpected provider")
    return len(rows)==len(expected)


def run(root, out, suites, live, resume):
    m = manifest(root, suites, live)
    out.mkdir(parents=True,exist_ok=True)
    manifest_file = out/"manifest.json"
    if resume:
        if m!=json.loads(manifest_file.read_text(encoding="utf-8")):
            raise ValueError("Run settings or checkout changed")
    else:
        with manifest_file.open("x",encoding="utf-8",newline="\n") as fh:
            fh.write(json.dumps(m,indent=2)+"\n")
    for suite in suites:
        path = out/(suite+".jsonl")
        if resume and path.exists() and checked(path, suite, m, partial=True):
            print(suite, "complete", flush=True)
            continue
        if m!=manifest(root, suites, live):
            raise ValueError("Checkout changed during run")
        runner = HERE/("continuity.py" if suite in STORIES else "bench.py")
        cmd = [sys.executable,"-u",str(runner),"--source",str(root),"--cases",str(HERE/(suite+".json")),
               "--out",str(path),"--luna" if live else "--dry"]
        if resume:
            cmd.append("--resume")
        print("starting",suite,flush=True)
        with (out/(suite+".log")).open("a" if resume else "x",encoding="utf-8") as fp:
            subprocess.run(cmd,check=True,stdout=fp,stderr=subprocess.STDOUT)
        checked(path, suite, m)
        if m!=manifest(root,suites,live):
            raise ValueError("Checkout changed during run")
        print(suite,"verified",flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--suites", choices=SUITES, nargs="+", default=SUITES)
    parser.add_argument("--luna",action="store_true",help="Use the authorized signed-in test session. Default is dry.")
    parser.add_argument("--resume",action="store_true")
    args = parser.parse_args()
    if len(args.suites)!=len(set(args.suites)):
        parser.error("Duplicate suite")
    run(args.source.resolve(), args.out.resolve(), args.suites, args.luna, args.resume)
