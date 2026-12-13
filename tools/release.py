"""Build an unsigned APK or review a separately signed one. Never sign or publish."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modules import release_info as product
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
        "apk_sha256": digest(path),
    }


def manifest(settings, channel):
    """Use the installed client's parser, without contacting a download service."""
    previous = settings["previousCode"]
    require(type(previous) is int and 0 <= previous < product.VERSION_CODE,
            "The release version must be newer than the deployed version")
    require(channel, "No verified update channel")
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
    draft = manifest(settings, product.channel_from_file(ROOT / "release-channel.json"))
    main_gate.current_run(REPO, sha, run)
    return {**info, "certificate_sha256": certificate, "manifest_draft": draft}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    build = sub.add_parser("unsigned", help="Local preparation only")
    build.add_argument("--proof", type=Path, required=True)
    build.add_argument("--offline", action="store_true")
    check = sub.add_parser("review", help="Read current main status and print a draft, without uploading")
    for name in ("proof", "signed", "settings"):
        check.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    require(__debug__ and sys.version_info[:2] == (3, 13), "Requires unoptimized Python 3.13")
    if args.mode == "unsigned":
        origin = delivery.provenance(args.proof)
        delivery.assemble(args.proof, origin, ["release"], args.offline)
        path = ROOT / "android/app/build/outputs/apk/release/app-release-unsigned.apk"
        info = {**inspect(path, origin), "unsigned_input": path.relative_to(ROOT).as_posix()}
    else:
        info = review(args.signed, args.proof, read(args.settings))
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, BadZipFile, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Release review stopped: {exc}") from exc
