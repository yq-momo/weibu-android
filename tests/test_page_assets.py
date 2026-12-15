"""The Web template and Android prebuilt page must load the queue exactly once."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from modules.page_assets import read_template, render_page, render_source
from prepare_android import prepare_android, validate_android
from server import make_server
from test_android_mirror import copy_minimal_package

ROOT = Path(__file__).resolve().parents[1]


class QueuePageTests(unittest.TestCase):
    def get_page(self, folder, prebuilt=None):
        db = shutil.copyfile(ROOT / 'weibu-v0.10.sqlite', folder / 'disposable.sqlite')
        server = make_server(db, html_path=prebuilt)
        try:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/?session={server.token}', timeout=4) as response:
                return response.read().replace(server.token.encode(), b'__WEIBU_SESSION__')
        finally:
            server.shutdown()
            server.server_close()

    def test_served_template_matches_android_asset(self):
        with tempfile.TemporaryDirectory() as folder:
            page = self.get_page(Path(folder))
            queue = (ROOT / 'modules/chat_queue_ui.js').read_bytes()
            self.assertEqual(page, render_page(ROOT))
            self.assertEqual(page.count(queue), 1)
            self.assertEqual(page, (ROOT / 'android/app/src/main/assets/index.html').read_bytes())

    def test_source_template_drift_reaches_http_and_is_detected_until_prepared(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_minimal_package(root)
            self.assertTrue(prepare_android(root).ok)
            template = root / 'frontend/index.html'
            marker = b'<!-- source drift fixture -->'
            source = template.read_bytes()
            self.assertEqual(source.count(b'</head>'), 1)
            template.write_bytes(source.replace(b'</head>', marker + b'</head>'))
            asset_name = 'android/app/src/main/assets/index.html'
            self.assertIn(asset_name, validate_android(root).different)
            self.assertTrue(prepare_android(root).ok)  # Isolate the second source edit.
            queue_path = root / 'modules/chat_queue_ui.js'
            queue_path.write_bytes(b'/* queue source drift fixture */\n' + queue_path.read_bytes())

            drift = validate_android(root)
            self.assertIn('android/app/src/main/assets/index.html', drift.different)
            self.assertEqual(read_template(root), template.read_bytes())
            self.assertIn(marker, render_source(root))
            self.assertNotIn(b'<!-- include:', render_source(root))
            check = subprocess.run(
                [sys.executable, str(root / 'prepare_android.py'), '--check'],
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertEqual(check.returncode, 1, check.stdout + check.stderr)

            # This is a real HTTP response from the normal Web path, using an
            # isolated source root; the browser bridge tests use raw source.
            with patch('server.ROOT', root):
                page = self.get_page(root)
            queue = queue_path.read_bytes()
            self.assertIn(marker, page)
            self.assertEqual(page.count(queue), 1)
            self.assertEqual(page, render_page(root))

            prepared = prepare_android(root)
            self.assertTrue(prepared.ok, prepared)
            asset = root / 'android/app/src/main/assets/index.html'
            self.assertEqual(asset.read_bytes(), page)
            check = subprocess.run(
                [sys.executable, str(root / 'prepare_android.py'), '--check'],
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_design_palette_and_illustration_sources(self):
        # Compare the flat colors block, not unrelated component examples.
        design = (ROOT / 'DESIGN.md').read_text(encoding='utf-8')
        palette = re.search(r'^colors:\s*\n((?:[ \t]+[^\n]+\n)+)', design, re.M)
        self.assertIsNotNone(palette)
        css = (ROOT / 'frontend/styles/base.css').read_text(encoding='utf-8')
        tokens = dict(re.findall(r'--([\w-]+):\s*(#[\da-fA-F]{6})\s*;', css))
        for line in palette[1].splitlines():
            name, color = line.strip().split(':', 1)
            with self.subTest(token=name):
                self.assertEqual(tokens.get(name), color.strip().strip('"').strip("'"))
        for asset in (ROOT / 'frontend/assets').glob('*.webp'):
            with self.subTest(illustration=asset.name):
                metadata = json.loads(asset.with_suffix('.webp.json').read_text(encoding='utf-8'))
                self.assertTrue(metadata['prompt'].strip())
                self.assertTrue(metadata['createdAt'])

    def test_all_sources_are_declared_once_and_assets_are_offline(self):
        frontend = ROOT / 'frontend'
        parts = re.findall(r'<!-- include: (\S+) -->', read_template(ROOT).decode())
        self.assertCountEqual(parts, [p.relative_to(frontend).as_posix()
                                      for p in frontend.rglob('*') if p.suffix in {'.js', '.css'}])
        source = render_source(ROOT)
        self.assertNotIn(b'@asset(', source)
        self.assertNotIn(b'<!-- include:', source)
        self.assertEqual(source.count(b'__WEIBU_SESSION__'), 1)
        for ext, mime in [('webp', b'image/webp'), ('ttf', b'font/ttf'), ('woff2', b'font/woff2')]:
            assets = list((frontend / 'assets').glob('*.' + ext))
            self.assertTrue(assets)
            self.assertEqual(source.count(b'data:' + mime + b';base64,'), len(assets))

    def test_offline_typefaces(self):
        css = (ROOT / 'frontend/styles/base.css').read_text(encoding='utf-8')
        for token, family, name in [
            ('song', 'ChillHuoFangSong ConBold', 'chillhuofangsong-conbold.woff2'),
            ('sans', 'Dinglie Song', 'dingliesong-20241217.woff2'),
        ]:
            with self.subTest(family=family):
                self.assertIn(f'--{token}: "{family}"', css)
                self.assertIn(f'@asset({name})', css)
                with (ROOT / 'frontend/assets' / name).open('rb') as font:
                    self.assertEqual(font.read(4), b'wOF2')

    def test_part_and_asset_drift_reach_both_render_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_minimal_package(root)
            self.assertTrue(prepare_android(root).ok)
            for part in ['styles/base.css', 'views/growth.js', 'assets/coast.webp']:
                with self.subTest(part=part):
                    old = render_source(root)
                    path = root / 'frontend' / part
                    path.write_bytes(path.read_bytes() + b'/* drift */')
                    self.assertNotEqual(old, render_source(root))
                    self.assertIn('android/app/src/main/assets/index.html', validate_android(root).different)
                    self.assertTrue(prepare_android(root).ok)
                    self.assertEqual((root / 'android/app/src/main/assets/index.html').read_bytes(),
                                     render_page(root))

    def test_malformed_empty_and_missing_dependencies_abort_preparation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_minimal_package(root)
            frontend = root / 'frontend'
            manifests = [
                ('<!-- include: boot.js -->' * 2, ValueError),
                ('<!-- include: ../boot.js -->', ValueError),
                ('<!-- include: /boot.js -->', ValueError),
                ('<!-- include: not-there.js -->', FileNotFoundError),
                ('<!-- include: empty.js -->', ValueError),
                ('@asset(missing.webp)', FileNotFoundError),
                ('@asset(blank.webp)', ValueError),
                ('@asset(../outside.png)', ValueError),
            ]
            (frontend / 'empty.js').write_text('  ')
            (frontend / 'assets/blank.webp').touch()
            for marker, error in manifests:
                with self.subTest(marker=marker):
                    (frontend / 'index.html').write_text('<body>' + marker + '</body>')
                    with self.assertRaises(error):
                        prepare_android(root)
                    self.assertFalse((root / 'android').exists())

    def test_missing_source_template_fails_instead_of_using_a_prebuilt_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_minimal_package(root)
            (root / 'frontend/index.html').unlink()
            with self.assertRaises(FileNotFoundError):
                render_source(root)
            with self.assertRaises(FileNotFoundError):
                render_page(root)
            with self.assertRaises(FileNotFoundError):
                prepare_android(root)

    def test_prebuilt_page_never_depends_on_a_javascript_comment(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_minimal_package(root)
            script = root / 'modules/chat_queue_ui.js'
            # A harmless edit that leaves the code intact, including the queue initialization.
            script.write_bytes(b'/* New description. */\n' + script.read_bytes().split(b'\n', 1)[1])
            prepare_android(root)
            asset = root / 'android/app/src/main/assets/index.html'
            page = self.get_page(root, prebuilt=asset)
            self.assertEqual(page.count(b'weibu-pending-chat-v1:'), 1)
            self.assertEqual(page, asset.read_bytes())

    def test_bad_template_cannot_silently_drop_or_duplicate_the_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copy_minimal_package(root)
            for tags in ('', '</body></body>'):
                with self.subTest(tags=tags):
                    (root / 'frontend/index.html').write_text('<body>__WEIBU_SESSION__' + tags)
                    with self.assertRaisesRegex(ValueError, 'body'):
                        prepare_android(root)
                    self.assertFalse((root / 'android').exists())
