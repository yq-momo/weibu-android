"""Set up or restore the Weibu production signing identity from a trusted terminal."""

import argparse
import base64
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile
import warnings

REPO = "yq-momo/weibu-android"
ENVIRONMENT = "production"
PREFIX = f"repos/{REPO}/environments/{ENVIRONMENT}"
CERT_VAR = "WEIBU_RELEASE_CERT_SHA256"
ALIAS = "weibu"
SECRET_NAMES = (
    "WEIBU_RELEASE_KEYSTORE_BASE64",
    "WEIBU_RELEASE_STORE_PASSWORD",
    "WEIBU_RELEASE_KEY_ALIAS",
    "WEIBU_RELEASE_KEY_PASSWORD",
)


def run(args, *, data=None, extra_env=None):
    result = subprocess.run(
        args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env={**os.environ, **(extra_env or {})}, check=False,
    )
    if result.returncode:
        # Never include a program's raw output in a diagnostic.
        step = " ".join(args[:2])
        raise RuntimeError(f"{step} failed (exit {result.returncode})")
    return result.stdout


def password(prompt):
    # Refuse noninteractive fallback, which could echo the password.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def keytool(command, path, store_password, *args):
    return run(
        ["keytool", command, "-storetype", "PKCS12", "-keystore", str(path),
         "-storepass:env", "WEIBU_SETUP_P12_PASSWORD", "-alias", ALIAS, *args],
        extra_env={"WEIBU_SETUP_P12_PASSWORD": store_password},
    )


def encrypt(keystore, store_password, recovery_password):
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for name, contents in (
            ("weibu-release.p12", keystore.read_bytes()),
            ("keystore-password.txt", store_password.encode()),
        ):
            info = tarfile.TarInfo(name)
            info.mode = 0o600
            info.size = len(contents)
            tar.addfile(info, io.BytesIO(contents))
    # Keep archive and passphrase out of the command line and terminal output.
    with tempfile.TemporaryFile() as password_file:
        password_file.write(recovery_password.encode() + b"\n")
        password_file.seek(0)
        return gpg(
            "--symmetric", data=archive.getvalue(), password_file=password_file,
            extra_args=["--cipher-algo", "AES256", "--s2k-digest-algo", "SHA512",
                        "--s2k-mode", "3", "--s2k-count", "65011712", "--compress-algo", "none"],
        )


def gpg(operation, *, data, password_file, extra_args=()):
    with tempfile.TemporaryDirectory() as gnupg:
        args = ["gpg", "--homedir", gnupg, "--no-options", "--batch", "--pinentry-mode",
                "loopback", "--passphrase-fd", str(password_file.fileno()), *extra_args,
                "--output", "-", operation]
        result = subprocess.run(
            args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            pass_fds=(password_file.fileno(),), check=False,
        )
        if result.returncode:
            raise RuntimeError("GPG could not encrypt or open the backup.")
        return result.stdout


def open_backup(ciphertext, recovery_password):
    if len(ciphertext) > 65536:
        raise RuntimeError("Unexpected backup size.")
    with tempfile.TemporaryFile() as password_file:
        password_file.write(recovery_password.encode() + b"\n")
        password_file.seek(0)
        plain = gpg("--decrypt", data=ciphertext, password_file=password_file)
    with tarfile.open(fileobj=io.BytesIO(plain), mode="r:gz") as tar:
        entries = tar.getmembers()
        if {entry.name for entry in entries} != {
            "weibu-release.p12", "keystore-password.txt"
        } or len(entries) != 2 or any(not e.isfile() or e.size > 16384 for e in entries):
            raise RuntimeError("Unexpected backup contents.")
        return (tar.extractfile("weibu-release.p12").read(),
                tar.extractfile("keystore-password.txt").read().decode())


def configured():
    """List the identity marker and the names of existing signing secrets."""
    variables = json.loads(run(["gh", "variable", "list", "--repo", REPO,
                                "--env", ENVIRONMENT, "--json", "name,value"]))
    names = json.loads(run(["gh", "secret", "list", "--repo", REPO,
                            "--env", ENVIRONMENT, "--json", "name"]))
    fingerprint = next((v["value"] for v in variables if v["name"] == CERT_VAR), None)
    return fingerprint, {item["name"] for item in names} & set(SECRET_NAMES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True, type=Path, help="Path to the encrypted backup")
    parser.add_argument("--configure", action="store_true", help="Write this identity to production")
    parser.add_argument("--ask-token", action="store_true", help="Read a repo-scoped token privately")
    args = parser.parse_args()
    if args.ask_token:
        if not args.configure:
            parser.error("--ask-token requires --configure")
        token = password("GitHub fine-grained token (hidden): ")
        if not token:
            raise RuntimeError("No token entered.")
        os.environ["GH_TOKEN"] = token

    fingerprint, names = configured() if args.configure else (None, set())
    if (fingerprint or names) and not args.backup.exists():
        raise RuntimeError("A signing setup already exists. Use the original encrypted backup.")
    if names and not fingerprint:
        raise RuntimeError("Existing signing secrets have no identity marker. Inspect production first.")

    os.umask(0o077)
    recovery = password("Backup recovery password (hidden): ")
    with tempfile.TemporaryDirectory() as tmp:
        keystore = Path(tmp) / "weibu-release.p12"
        if args.backup.exists():
            data, store_password = open_backup(args.backup.read_bytes(), recovery)
            keystore.write_bytes(data)
        else:
            if len(recovery) < 20 or recovery != password("Repeat recovery password (hidden): "):
                raise RuntimeError("Use a matching recovery password of at least 20 characters.")
            store_password = secrets.token_urlsafe(32)
            keytool("-genkeypair", keystore, store_password, "-keyalg", "RSA", "-keysize", "3072",
                    "-validity", "10000", "-dname", "CN=Weibu Android Release")
            ciphertext = encrypt(keystore, store_password, recovery)
            if open_backup(ciphertext, recovery) != (keystore.read_bytes(), store_password):
                raise RuntimeError("Backup round-trip failed.")
            with tempfile.NamedTemporaryFile(dir=args.backup.parent) as file:
                file.write(ciphertext)
                file.flush()
                os.fsync(file.fileno())
                os.link(file.name, args.backup)
            print(f"Encrypted backup saved to {args.backup}", flush=True)

        cert = keytool("-exportcert", keystore, store_password)
        digest = hashlib.sha256(cert).hexdigest()
        print(f"Signing certificate SHA-256: {digest}", flush=True)
        if not args.configure:
            return
        if fingerprint is not None and fingerprint.lower().replace(":", "") != digest:
            raise RuntimeError("This backup belongs to a different signing identity.")
        if fingerprint is None:
            # POST is create-only. Concurrent setup cannot replace the other identity marker.
            run(["gh", "api", "--method", "POST", f"{PREFIX}/variables",
                 "-f", f"name={CERT_VAR}", "-f", f"value={digest}"])
        values = (
            base64.b64encode(keystore.read_bytes()), store_password.encode(),
            ALIAS.encode(), store_password.encode(),
        )
        for name, value in zip(SECRET_NAMES, values):
            run(["gh", "secret", "set", name, "--repo", REPO, "--env", ENVIRONMENT], data=value)
        saved_cert, saved_names = configured()
        if saved_cert != digest or saved_names != set(SECRET_NAMES):
            raise RuntimeError("GitHub did not report all four signing secrets and the certificate.")
        print("Production signing settings saved. Keep the encrypted backup and password separately.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, tarfile.TarError, getpass.GetPassWarning) as error:
        sys.exit(str(error))
