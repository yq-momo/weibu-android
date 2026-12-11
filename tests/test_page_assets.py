"""The Web template and Android prebuilt page must load the queue exactly once."""
import shutil
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from prepare_android import prepare_android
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
            self.assertEqual(page.count((ROOT / 'modules/chat_queue_ui.js').read_bytes()), 1)
            self.assertEqual(page, (ROOT / 'android/app/src/main/assets/index.html').read_bytes())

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
