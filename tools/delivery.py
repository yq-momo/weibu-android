"""Build or independently verify test-only Android bundles from a verified checkout."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prepare_android import validate_android
from tools import apk, evidence
from tools.evidence import digest, read, require, write


def provenance(proof, push_run=None):
    source = evidence.identity()
    if push_run:
        source["event"] = "push"
    report = evidence.verify(proof, source, expected_run=push_run)
    require(validate_android().ok, "Android mirror is out of date")
    require(report["python"].split(".")[:2] == ["3", "13"], "Use Python 3.13 for Android")
    origin = report["source"]
    return {
        "source_sha": source["commit"], "source_tree": source["tree"],
        "source_parents": source["parents"], "source_event": origin["event"],
        "source_workflow_run_id": origin["run"], "source_attempt": origin["attempt"],
        "quality_sha256": digest(proof / "report.json"),
    }


def receipt(info):
    return ":".join(info[key] for key in ("source_sha", "source_tree", "quality_sha256"))


def apk_name(info, variant):
    # Unzipped Actions artifacts take their name from the file, including on reruns.
    return f"weibu-{variant}-{info['source_sha'][:12]}-{info['quality_sha256'][:10]}.apk"


def sums(info):
    return f"{info['sha256']}  {info['apk']}\n"


def description(info):
    return "\n".join((
        f"微步 Android 测试包 · {info['build_type']}",
        f"{info['package']}  {info['version_name']} ({info['version_code']})",
        "提交 " + info["source_sha"], "验收报告 SHA-256 " + info["quality_sha256"],
        "APK SHA-256 " + info["sha256"], "调试签名 SHA-256 " + info["certificate_sha256"],
        "仅供验收。请使用虚构数据，不要输入正式密钥。若签名冲突，请先保留原安装和数据。",
        "体验版内含虚构一周记录。" if info["build_type"] == "preview" else "此版不含一周样例。",
        "",
    ))


def prepare_bundle(folder, built, variant, origin):
    folder.mkdir()
    target = folder / apk_name(origin, variant)
    shutil.copyfile(built, target)
    details, signature = apk.inspect(target, variant, receipt(origin))
    info = {**origin, **details}
    write(folder / "BUILD-INFO.json", info)
    for name, content in (("SIGNATURE.txt", signature), ("BUILD-INFO.txt", description(info)),
                          ("SHA256SUMS", sums(info))):
        (folder / name).write_text(content, encoding="utf-8", newline="\n")
    return info


def verify_bundle(folder, variant, origin):
    name = apk_name(origin, variant)
    expected = {name, "BUILD-INFO.json", "BUILD-INFO.txt", "SHA256SUMS", "SIGNATURE.txt"}
    require({p.name for p in folder.iterdir()} == expected
            and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()), "Wrong bundle files")
    details, signature = apk.inspect(folder / name, variant, receipt(origin))
    info = {**origin, **details}
    require(read(folder / "BUILD-INFO.json") == info, "Download metadata disagrees with APK")
    for file, text in (("SHA256SUMS", sums(info)), ("BUILD-INFO.txt", description(info)),
                       ("SIGNATURE.txt", signature)):
        require((folder / file).read_text(encoding="utf-8") == text, "Inconsistent " + file)
    return info


def verify_bundles(out, variants, origin):
    packages = {v: verify_bundle(out / v, v, origin) for v in variants}
    require(len({info["certificate_sha256"] for info in packages.values()}) == 1,
            "Mismatched test signing certificates")
    return packages


def assemble(proof, origin, variants, offline):
    gradle = shutil.which("gradle")
    require(gradle, "Install Gradle 8.9")
    tasks = [":app:assemble" + v.capitalize() for v in variants]
    args = [gradle, "-p", "android", "--no-daemon", "--max-workers=2", "-PweibuReceipt=" + receipt(origin)]
    if offline:
        args.append("--offline")
    subprocess.run([*args, *tasks], cwd=ROOT, check=True)
    require(provenance(proof) == origin, "Source or proof changed during Android build")


def build(out, proof, origin, variants, offline):
    require(not os.path.lexists(out), "Use a new output directory")
    assemble(proof, origin, variants, offline)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        root = Path(temp) / "bundles"
        root.mkdir()
        certificates = set()
        for variant in variants:
            built = ROOT / "android/app/build/outputs/apk" / variant / f"app-{variant}.apk"
            info = prepare_bundle(root / variant, built, variant, origin)
            certificates.add(info["certificate_sha256"])
        require(len(certificates) == 1, "Mismatched test signing certificates")
        require(not os.path.lexists(out), "Output appeared during build")
        root.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify"])
    parser.add_argument("--proof", type=Path, required=True, help="Directory from quality.py full")
    parser.add_argument("--out", type=Path, required=True, help="Parent of variant folders")
    parser.add_argument("--variants", nargs="+", choices=apk.VARIANTS, default=["preview", "candidate"])
    parser.add_argument("--push-run", nargs=2, metavar=("ID", "ATTEMPT"))
    parser.add_argument("--offline", action="store_true", help="Use Gradle's offline dependency cache")
    args = parser.parse_args()
    require(__debug__ and sys.version_info[:2] == (3, 13), "Requires unoptimized Python 3.13")
    require(len(set(args.variants)) == len(args.variants), "Duplicate variants")
    origin = provenance(args.proof, tuple(args.push_run) if args.push_run else None)
    if args.action == "build":
        build(args.out, args.proof, origin, args.variants, args.offline)
    for info in verify_bundles(args.out, args.variants, origin).values():
        print(info["package"], info["apk"], info["sha256"], flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, BadZipFile, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Delivery stopped: {exc}") from exc
