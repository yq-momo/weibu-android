"""Release handoff without network, release keys, or a write-capable client."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import apk, release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.pin = "a" * 64
        self.settings = dict(source_sha="b" * 40, payload_sha256="c" * 64, certificate_sha256=self.pin,
                             previousCode=apk.VERSION_CODE - 1, notes="合成验收",
                             downloadUrl="https://example.invalid/application.apk")
        self.channel = "https://example.invalid/releases.json"
        self.signature = ("Verified using v2 scheme (APK Signature Scheme v2): true\nNumber of signers: 1\n"
                          "Signer #1 certificate DN: CN=Fictional Fixture, C=XX\n"
                          "Signer #1 certificate SHA-256 digest: " + self.pin)

    def test_client_must_find_an_upgrade_on_a_realistic_https_channel(self):
        manifest = release.manifest(self.settings, self.channel)
        self.assertEqual(manifest["versionCode"], apk.VERSION_CODE)
        self.assertEqual(manifest["applicationId"], apk.PACKAGE)
        for change in (dict(previousCode=apk.VERSION_CODE), dict(previousCode=True),
                       dict(previousCode=apk.VERSION_CODE + 1), dict(downloadUrl="file:///fake"),
                       dict(notes="x" * 12001)):
            with self.assertRaises(ValueError):
                release.manifest({**self.settings, **change}, self.channel)
        with self.assertRaises(ValueError):
            release.manifest(self.settings, "")

    def test_release_has_no_debug_flag_and_uses_the_pinned_external_certificate(self):
        text = (f"package: name='{apk.PACKAGE}' versionCode='{apk.VERSION_CODE}' "
                f"versionName='{apk.VERSION_NAME}'\napplication-label:'微步'\nsdkVersion:'24'\n"
                "targetSdkVersion:'35'\nnative-code: 'arm64-v8a' 'x86_64'")
        self.assertEqual(apk.check_badging(text, "release"), apk.PACKAGE)
        with self.assertRaisesRegex(ValueError, "debug flag"):
            apk.check_badging(text + "\napplication-debuggable", "release")
        self.assertEqual(apk.check_signature(self.signature, release_pin=self.pin), self.pin)
        for report, pin in ((self.signature, "f" * 64),
                            (self.signature.replace("Fictional Fixture", "Android Debug"), self.pin)):
            with self.assertRaisesRegex(ValueError, "identity"):
                apk.check_signature(report, release_pin=pin)

    def test_dex_and_new_entries_change_the_unsigned_payload(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "fixture.apk"
            def payload(**entries):
                with ZipFile(path, "w") as z:
                    for name, value in entries.items():
                        z.writestr(name, value)
                return release.payload_digest(path)
            original = {"classes.dex": b"test", "assets/index.html": b"page"}
            expected = payload(**original)
            self.assertEqual(expected, payload(**dict(reversed(original.items()))))
            for changed in ({"classes.dex": b"different"}, {"classes2.dex": b"another"}):
                self.assertNotEqual(expected, payload(**{**original, **changed}))

    def test_review_rechecks_main_and_never_treats_a_missing_pin_as_debug(self):
        origin = {"source_sha": self.settings["source_sha"]}
        run = ("42", "1")
        info = dict(apk_sha256="fixture", payload_sha256=self.settings["payload_sha256"])
        with patch.object(release.main_gate, "current_run", return_value=run) as gate, \
             patch.object(release.delivery, "provenance", return_value=origin) as verified, \
             patch.object(release, "digest", return_value="fixture"), \
             patch.object(apk, "signature_report", return_value=self.signature), \
             patch.object(release, "inspect", return_value=info), \
             patch.object(release.product, "channel_from_file", return_value=self.channel):
            result = release.review("fixture", "proof", self.settings)
            self.assertEqual(result["manifest_draft"]["versionName"], apk.VERSION_NAME)
            verified.assert_called_once_with("proof", run)
            self.assertEqual(gate.call_count, 2)
            gate.assert_called_with(release.REPO, origin["source_sha"], run)
            for bad in (dict(certificate_sha256=None), dict(payload_sha256="d" * 64)):
                with self.assertRaises(ValueError):
                    release.review("fixture", "proof", {**self.settings, **bad})
            gate.side_effect = [run, ValueError("main moved")]
            with self.assertRaisesRegex(ValueError, "main moved"):
                release.review("fixture", "proof", self.settings)


if __name__ == "__main__":
    unittest.main()
