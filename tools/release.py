"""Build an unsigned APK or review a separately signed one. Never sign or publish."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import shutil
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules import release_info as product
from modules import app_update
from tools import apk, delivery, main_gate
from tools.evidence import digest, read, require
from tools.preview_sync import REPO


def payload_digest(path):
    """APK v2/v3 signing can change ZIP offsets. Bind every uncompressed entry, including DEX."""
    result = hashlib.sha256()
    with ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            result.update(name.encode("utf-8") + b"\0")
            with archive.open(name) as entry:
                result.update(hashlib.file_digest(entry, "sha256").digest())
    return result.hexdigest()


def inspect(path, origin):
    apk.inspect_package(path, "release")
    apk.check_contents(path, "release", delivery.receipt(origin))
    return {
        **origin, "applicationId": product.PACKAGE, "versionCode": product.VERSION_CODE,
        "versionName": product.VERSION_NAME, "payload_sha256": payload_digest(path),
        "apk_sha256": digest(path), "apk_bytes": Path(path).stat().st_size,
    }


def manifest(settings, channel, info=None):
    """Use the installed client's parser, without contacting a download service."""
    previous = settings["previousCode"]
    require(type(previous) is int and 0 <= previous < product.VERSION_CODE,
            "The release version must be newer than the deployed version")
    require(channel, "No verified update channel")
    if channel == app_update.FEED:
        require(info and info["applicationId"] == product.PACKAGE
                and info["versionCode"] == product.VERSION_CODE
                and info["versionName"] == product.VERSION_NAME,
                "Missing or mismatched verified APK")
        url = app_update.apk_url(product.VERSION_CODE)
        require(settings.get("downloadUrl", url) == url, "Unexpected release repository or tag")
        draft = {
            "schemaVersion": 2, "applicationId": product.PACKAGE, "versionCode": product.VERSION_CODE,
            "versionName": product.VERSION_NAME, "notes": settings["notes"], "downloadUrl": url,
            "apkSha256": info["apk_sha256"], "apkBytes": info["apk_bytes"],
            "certificateSha256": settings["certificate_sha256"], "minSdk": 24,
        }
        return app_update.parse(json.dumps(draft, ensure_ascii=False).encode("utf-8"))
    draft = {
        "schemaVersion": 1, "applicationId": product.PACKAGE, "versionCode": product.VERSION_CODE,
        "versionName": product.VERSION_NAME, "notes": settings["notes"],
        "downloadUrl": settings["downloadUrl"],
    }
    raw = json.dumps(draft, ensure_ascii=False).encode("utf-8")
    result = product.check_update({"versionCode": previous}, channel,
                                  opener=lambda req, timeout: io.BytesIO(raw))
    require(result["status"] == "available", "Update manifest would be rejected by the app")
    return draft


def review(path, proof, settings):
    # The caller must separately protect the reviewed inputs and the authorization decision.
    sha = settings["source_sha"]
    run = main_gate.current_run(REPO, sha)
    origin = delivery.provenance(proof, run)
    require(origin["source_sha"] == sha, "Wrong source for release")
    pin = settings["certificate_sha256"]
    require(isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin), "Missing release certificate")
    before = digest(path)
    certificate = apk.check_signature(apk.signature_report(path), release_pin=pin)
    info = inspect(path, origin)
    require(info["apk_sha256"] == before and info["payload_sha256"] == settings["payload_sha256"],
            "Payload changed after unsigned review")
    draft = manifest(settings, product.channel_from_file(ROOT / "release-channel.json"), info)
    main_gate.current_run(REPO, sha, run)
    return {**info, "certificate_sha256": certificate, "manifest_draft": draft}


def package(path, proof, settings, out):
    """Stage just two reviewed public assets locally. Never upload a key, settings, or source records."""
    out = Path(out).resolve()
    require(not out.is_relative_to(ROOT) and not out.exists(), "Use a new directory outside the repository")
    reviewed = review(path, proof, settings)
    manifest = reviewed["manifest_draft"]
    require(manifest["schemaVersion"] == 2, "Direct APK channel is not configured")
    tag = "weibu-v" + str(manifest["versionCode"])
    name = manifest["downloadUrl"].rsplit("/", 1)[1]
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as folder:
        staged = Path(folder) / tag
        staged.mkdir()
        apk_file = staged / name
        shutil.copyfile(path, apk_file)
        require(apk_file.stat().st_size == manifest["apkBytes"] and digest(apk_file) == manifest["apkSha256"],
                "Signed APK changed during staging")
        raw = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        require(app_update.parse(raw) == manifest, "Invalid release metadata")
        (staged / "weibu-update.json").write_bytes(raw)
        require(not out.exists(), "Destination in use")
        staged.rename(out)
    return {"tag": tag, "target": reviewed["source_sha"], "assets": [name, "weibu-update.json"],
            "directory": str(out), "apk_sha256": reviewed["apk_sha256"], "published": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    build = sub.add_parser("unsigned", help="Local preparation only")
    build.add_argument("--proof", type=Path, required=True)
    build.add_argument("--offline", action="store_true")
    check = sub.add_parser("review", help="Read current main status and print a draft, without uploading")
    stage = sub.add_parser("package", help="Inspect and stage two files for a manual GitHub Release")
    for name in ("proof", "signed", "settings"):
        check.add_argument("--" + name, type=Path, required=True)
        stage.add_argument("--" + name, type=Path, required=True)
    stage.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    require(__debug__ and sys.version_info[:2] == (3, 13), "Requires unoptimized Python 3.13")
    if args.mode == "unsigned":
        origin = delivery.provenance(args.proof)
        delivery.assemble(args.proof, origin, ["release"], args.offline)
        path = ROOT / "android/app/build/outputs/apk/release/app-release-unsigned.apk"
        info = {**inspect(path, origin), "unsigned_input": path.relative_to(ROOT).as_posix()}
    elif args.mode == "package":
        info = package(args.signed, args.proof, read(args.settings), args.out)
    else:
        info = review(args.signed, args.proof, read(args.settings))
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, BadZipFile, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Release review stopped: {exc}") from exc
