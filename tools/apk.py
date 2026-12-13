"""Inspect signed acceptance APKs without executing or unmarshalling their contents."""
import io
import os
from pathlib import Path
import py_compile
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from modules.release_info import PACKAGE, VERSION_CODE, VERSION_NAME
from tools.evidence import digest, require
from tools.iteration import ROOT

VARIANTS = {
    "preview": (".preview", "-preview", "微步 · 体验"),
    "candidate": (".candidate", "-candidate", "微步 · 候选"),
    "debug": ("", "", "微步"),
}


def check_modules(archive, variant):
    sources = [ROOT / "server.py", *sorted((ROOT / "modules").glob("*.py"))]
    if variant == "preview":
        sources.extend([ROOT / "preview/preview_runtime.py", ROOT / "preview/week.py"])
    require(sorted(archive.namelist()) == sorted(p.name + "c" for p in sources),
            "Unexpected packaged Python inventory, check the offline sample boundary")
    # Compile only our checkout. Timestamps and source sizes in PEP 552 headers vary.
    with TemporaryDirectory() as temp:
        for source in sources:
            name = source.name + "c"
            compiled = Path(temp) / name
            py_compile.compile(str(source), cfile=str(compiled), dfile=source.name, doraise=True,
                               optimize=0)
            actual, expected = archive.read(name), compiled.read_bytes()
            require(actual[:4] == expected[:4] and actual[16:] == expected[16:],
                    f"Python bytecode differs from source: {name}. Use the same Python as Gradle.")
    return len(sources)


def check_contents(path, variant, receipt):
    assets = {"index.html", "weibu-seed.sqlite", "release-channel.json", "weibu-build.txt"}
    with ZipFile(path) as apk:
        names = apk.namelist()
        require(len(names) == len(set(names)) and apk.testzip() is None, "Corrupt or ambiguous APK")
        for name in names:
            if name.startswith("assets/") and not name.startswith("assets/chaquopy/"):
                require(name[7:] in assets, "Unexpected application asset")
            require(not name.lower().endswith((".jks", ".keystore", ".env", "model-config.json")),
                    "Private file in APK")
        require(apk.read("assets/weibu-build.txt") == (receipt + "\n").encode(), "Stale APK receipt")
        for name in assets - {"weibu-build.txt"}:
            expected = ROOT / "android/app/src/main/assets" / name
            require(apk.read("assets/" + name) == expected.read_bytes(), "Wrong APK asset: " + name)
        with ZipFile(io.BytesIO(apk.read("assets/chaquopy/app.imy"))) as modules:
            return check_modules(modules, variant)


def check_badging(text, variant):
    app_id, version, label = VARIANTS['debug' if variant == 'release' else variant]
    package = PACKAGE + app_id
    expected = (f"package: name='{package}' versionCode='{VERSION_CODE}' "
                f"versionName='{VERSION_NAME}{version}'")
    require(text.startswith(expected), "Wrong application ID or version")
    require(("application-debuggable" in text.splitlines()) == (variant != "release"),
            "Wrong APK debug flag")
    for required in ("sdkVersion:'24'", "targetSdkVersion:'35'",
                     "native-code: 'arm64-v8a' 'x86_64'", f"application-label:'{label}'"):
        require(required in text.splitlines(), "APK metadata mismatch: " + required)
    return package


def check_signature(text, *, release_pin=None):
    certificate = re.search(r"Signer #1 certificate SHA-256 digest: ([a-f0-9]{64})\b", text)
    require("Verified using v2 scheme (APK Signature Scheme v2): true" in text
            and "Number of signers: 1" in text.splitlines()
            and certificate, "Expected a single verified signature")
    debug = re.search(r"Signer #1 certificate DN: .*CN=Android Debug(?:,|$)", text, re.M)
    fingerprint = certificate.group(1)
    if release_pin is None:
        require(debug, "Expected an Android Debug certificate")
    else:
        require(not debug and fingerprint == release_pin, "Release signing identity mismatch")
    return fingerprint


def build_tools():
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ["ANDROID_SDK_ROOT"])
    return sdk / "build-tools/35.0.0"


def signature_report(path):
    return subprocess.check_output(
        ["java", "-jar", build_tools() / "lib/apksigner.jar", "verify", "--verbose",
         "--print-certs", path], encoding="utf-8")


def inspect_package(path, variant):
    path = Path(path)
    aapt = build_tools() / ("aapt.exe" if os.name == "nt" else "aapt")

    def inspect_name(target):
        # Windows aapt 35.0.0 can misread non-ASCII argv paths. The OS handles
        # a Unicode working directory correctly, so only pass a basename.
        badging = subprocess.check_output([aapt.resolve(), "dump", "badging", target.name],
                                          cwd=target.parent, encoding="utf-8")
        return check_badging(badging, variant)

    if path.name.isascii() and not path.name.startswith("-"):
        return inspect_name(path)
    with TemporaryDirectory() as temp:
        alias = Path(temp) / "inspect.apk"
        shutil.copyfile(path, alias)
        require(digest(alias) == digest(path), "APK changed while staging for aapt")
        return inspect_name(alias)


def inspect(path, variant, receipt):
    signature = signature_report(path)
    cert = check_signature(signature)
    package = inspect_package(path, variant)
    count = check_contents(path, variant, receipt)
    return {
        "apk": path.name, "sha256": digest(path), "package": package, "build_type": variant,
        "version_code": VERSION_CODE, "version_name": VERSION_NAME + VARIANTS[variant][1],
        "certificate_sha256": cert, "python_modules": count,
    }, signature
