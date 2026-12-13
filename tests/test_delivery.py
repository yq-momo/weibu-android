"""Offline delivery counterexamples. Real APK inspection runs after the full suite."""
from pathlib import Path
import py_compile
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from android_smoke import Emulator, exercise
from tools import apk, delivery, evidence, main_gate
from tools.preview_sync import WORKFLOW


class MainGateTests(unittest.TestCase):
    def setUp(self):
        self.sha = "b" * 40
        self.repo = "example/test"
        self.green = {
            "head_sha": self.sha, "head_branch": "main", "event": "push", "path": WORKFLOW,
            "id": 42, "run_number": 5, "run_attempt": 1, "head_repository": {"full_name": self.repo},
            "status": "completed", "conclusion": "success",
        }

    def select(self, *runs, expected=None):
        return main_gate.eligible(self.repo, self.sha, self.sha, runs, expected)

    def test_manual_rebuild_does_not_pick_a_stale_green_run(self):
        self.assertEqual(self.select(self.green), ("42", "1"))
        for status, conclusion in (("queued", None), ("in_progress", None), ("completed", "cancelled"),
                                   ("completed", "failure"), ("completed", "skipped")):
            latest = dict(self.green, id=43, run_number=6, status=status, conclusion=conclusion)
            with self.subTest(status=status, conclusion=conclusion), self.assertRaises(ValueError):
                self.select(latest, self.green)

    def test_trigger_replay_wrong_event_branch_source_and_moving_tip_are_blocked(self):
        self.assertEqual(self.select(dict(self.green, run_attempt=2)), ("42", "2"))
        with self.assertRaisesRegex(ValueError, "superseded"):
            self.select(dict(self.green, run_attempt=2), expected=("42", "1"))
        with self.assertRaisesRegex(ValueError, "moved"):
            main_gate.eligible(self.repo, self.sha, "c" * 40, [self.green])
        for replacement in (dict(event="pull_request"), dict(head_sha="a" * 40), dict(path="other"),
                            dict(head_branch="dev/test"), dict(head_repository={"full_name": "other/fork"})):
            with self.subTest(change=replacement), self.assertRaises(ValueError):
                self.select({**self.green, **replacement})


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def preview_badging(self):
        return (f"package: name='{apk.PACKAGE}.preview' versionCode='{apk.VERSION_CODE}' "
                f"versionName='{apk.VERSION_NAME}-preview'\napplication-label:'微步 · 体验'\n"
                "application-debuggable\nsdkVersion:'24'\ntargetSdkVersion:'35'\n"
                "native-code: 'arm64-v8a' 'x86_64'")

    def test_badging_reads_the_exact_apk_in_unicode_folders_and_filenames(self):
        folder = self.root / "微步 交付"
        folder.mkdir()
        observed = []

        def dump(args, **opts):
            self.assertEqual(args[1:3], ["dump", "badging"])
            self.assertTrue(Path(args[0]).is_absolute())
            name = str(args[3])
            self.assertTrue(name.isascii() and not name.startswith("-"))
            self.assertEqual(name, Path(name).name)
            target = Path(opts["cwd"]) / name
            observed.append(target)
            self.assertEqual(target.read_bytes(), path.read_bytes())
            return self.preview_badging()

        with patch.object(apk, "build_tools", return_value=self.root / "sdk"), \
                patch.object(apk.subprocess, "check_output", side_effect=dump):
            for name in ("weibu-preview.apk", "微步 体验.apk", "-sample.apk"):
                with self.subTest(name=name):
                    path = folder / name
                    contents = name.encode("utf-8")
                    path.write_bytes(contents)
                    self.assertEqual(apk.inspect_package(path, "preview"), apk.PACKAGE + ".preview")
                    self.assertEqual(path.read_bytes(), contents)
                    if observed[-1] != path:
                        self.assertFalse(observed[-1].exists())
        self.assertEqual(len(observed), 3)

    def test_badging_refuses_an_incomplete_staging_copy(self):
        path = self.root / "体验.apk"
        path.write_bytes(b"original")
        with patch.object(apk, "build_tools", return_value=self.root), \
                patch.object(apk.shutil, "copyfile", side_effect=lambda _, dest: dest.write_bytes(b"short")), \
                patch.object(apk.subprocess, "check_output") as dump:
            with self.assertRaisesRegex(ValueError, "APK changed"):
                apk.inspect_package(path, "preview")
            dump.assert_not_called()

    def test_wrong_package_and_non_debug_signer_are_rejected(self):
        text = self.preview_badging()
        apk.check_badging(text, "preview")
        for changed in (text.replace("application-debuggable", ""), text.replace(" 'x86_64'", ""),
                        text.replace(".preview'", ".candidate'")):
            with self.assertRaises(ValueError):
                apk.check_badging(changed, "preview")
        signature = ("Verified using v2 scheme (APK Signature Scheme v2): true\nNumber of signers: 1\n"
                     "Signer #1 certificate DN: CN=Android Debug, C=XX\n"
                     "Signer #1 certificate SHA-256 digest: " + "a" * 64)
        self.assertEqual(apk.check_signature(signature), "a" * 64)
        for changed in (signature.replace("Debug", "Other"), signature.replace("true", "false")):
            with self.assertRaises(ValueError):
                apk.check_signature(changed)

    def test_stale_bytecode_same_filename_and_leaked_sample_are_rejected(self):
        source = self.root / "server.py"
        source.write_text("version = 1\n")
        bytecode = self.root / "server.pyc"
        py_compile.compile(str(source), cfile=str(bytecode), dfile=source.name, doraise=True)
        with patch.object(apk, "ROOT", self.root), ZipFile(self.root / "app.imy", "w") as z:
            z.write(bytecode, bytecode.name)
            self.assertEqual(apk.check_modules(z, "candidate"), 1)
            source.write_text("version = 2\n")
            with self.assertRaisesRegex(ValueError, "bytecode"):
                apk.check_modules(z, "candidate")
            z.writestr("week.pyc", b"sample")
            with self.assertRaisesRegex(ValueError, "inventory"):
                apk.check_modules(z, "candidate")

    def test_stale_receipt_or_private_asset_prevents_packaging(self):
        path = self.root / "fixture.apk"
        with ZipFile(path, "w") as z:
            z.writestr("assets/weibu-build.txt", "before\n")
        with self.assertRaisesRegex(ValueError, "receipt"):
            apk.check_contents(path, "preview", "after")
        with ZipFile(path, "a") as z:
            z.writestr("assets/unintended.sqlite", "fictional")
        with self.assertRaisesRegex(ValueError, "asset"):
            apk.check_contents(path, "preview", "before")

    def test_emulator_requires_matching_signatures_and_two_fresh_package_ids(self):
        variants = ("preview", "candidate")
        signatures = [{"certificate_sha256": v} for v in variants]
        with patch.object(delivery, "verify_bundle", side_effect=signatures), self.assertRaisesRegex(
                ValueError, "Mismatched"):
            delivery.verify_bundles(self.root, variants, {})
        with self.assertRaisesRegex(ValueError, "emulator"):
            Emulator("physical-serial", 5037, self.root)
        device = Emulator.__new__(Emulator)
        info = {v: {"package": "com.weibu.local." + v} for v in variants}
        for existing in ("", "package:android\npackage:com.weibu.local.candidate"):
            with patch.object(device, "shell", return_value=existing), patch.object(device, "install") as install:
                with self.assertRaises(ValueError):
                    exercise(device, self.root, info)
                install.assert_not_called()

    def test_direct_downloads_identify_the_variant_and_same_commit_reruns(self):
        source = {"source_sha": "a" * 40, "quality_sha256": "b" * 64}
        preview = delivery.apk_name(source, "preview")
        self.assertTrue(preview.startswith("weibu-preview-") and preview.endswith(".apk"))
        self.assertNotEqual(preview, delivery.apk_name(source, "candidate"))
        self.assertNotEqual(preview, delivery.apk_name({**source, "quality_sha256": "c" * 64}, "preview"))

    def test_modified_download_metadata_cannot_be_verified(self):
        origin = {"source_sha": "c" * 40, "source_tree": "d" * 40, "quality_sha256": "e" * 64}
        details = dict(apk=delivery.apk_name(origin, "candidate"), build_type="candidate", package="test",
                       sha256="a" * 64, certificate_sha256="b" * 64, version_name="test", version_code=1)
        path = self.root / "test.apk"
        path.write_bytes(b"fixture")
        folder = self.root / "candidate"
        with patch.object(apk, "inspect", return_value=(details, "test signature")):
            info = delivery.prepare_bundle(folder, path, "candidate", origin)
            self.assertEqual(info, delivery.verify_bundle(folder, "candidate", origin))
            evidence.write(folder / "BUILD-INFO.json", {**info, "source_sha": "wrong"})
            with self.assertRaisesRegex(ValueError, "metadata"):
                delivery.verify_bundle(folder, "candidate", origin)


if __name__ == "__main__":
    unittest.main()
