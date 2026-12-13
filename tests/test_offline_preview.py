"""Verify isolation and lifecycle for the offline browser and Android previews."""

import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'modules')]

from gateway import GatewayBusiness
from preview.preview_runtime import prepare_demo
from preview.week import populate_week
from tools.preview_local import preview_server, open_browser_preview
from weekday_fixture import build_week


class OfflinePreviewTests(unittest.TestCase):
    def test_android_first_launch_keeps_subsequent_edits_and_seed_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'preview-week.sqlite'
            seed = Path(td) / 'seed.sqlite'
            shutil.copyfile(ROOT / 'weibu-v0.10.sqlite', seed)
            before = seed.read_bytes()
            prepare_demo(seed, path)
            business = GatewayBusiness(path)
            try:
                self.assertGreater(len(business.projection()['actions']), 5)
                subject = business.c.execute("SELECT id FROM actions WHERE title='写一段开场白'").fetchone()[0]
                business.command('editAction', {'title': '个人编辑示例', 'actionId': subject},
                                 'preview-edit', business.rev())
            finally:
                business.c.close()
            saved = path.read_bytes()
            prepare_demo(seed, path)
            self.assertEqual(seed.read_bytes(), before)
            self.assertEqual(path.read_bytes(), saved)
            with self.assertRaises(FileExistsError):
                build_week(path)
            with self.assertRaises(ValueError):
                populate_week(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM actions WHERE title='个人编辑示例'").fetchone(), (1,))

    def test_preview_and_packaging_reject_unrelated_records_before_publishing(self):
        from prepare_android import prepare_android
        from test_android_mirror import copy_minimal_package

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            copy_minimal_package(root)
            seed = root / 'weibu-v0.10.sqlite'
            with closing(sqlite3.connect(seed)) as db, db:
                db.execute('CREATE TABLE unrelated_notes (body TEXT)')
                db.execute("INSERT INTO unrelated_notes VALUES ('synthetic marker')")
            destination = root / 'preview-week.sqlite'
            for name, action in [('preview', lambda: prepare_demo(seed, destination)),
                                 ('package', lambda: prepare_android(root))]:
                with self.subTest(name=name):
                    with self.assertRaisesRegex(RuntimeError, 'Nonempty seed'):
                        action()
                    self.assertFalse(destination.exists())
                    self.assertFalse((root / 'android').exists())

    def test_desktop_preview_is_serving_when_opened_and_disposes_on_enter(self):
        def open_page(url):
            with urllib.request.urlopen(url, timeout=5) as page:
                self.assertEqual(page.status, 200)
                self.assertIn('与微步聊聊', page.read().decode())
            return True

        with preview_server() as server:
            path = server.db
            url = f'http://127.0.0.1:{server.server_port}/?session={server.token}'
            with patch('webbrowser.open', side_effect=open_page) as launch, \
                    patch('builtins.input', return_value='') as enter:
                open_browser_preview(server, url)
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(enter.call_count, 1)
        self.assertFalse(path.exists())

    def test_preview_is_loopback_only_disposable_and_does_not_accept_credentials(self):
        for empty in (False, True):
            with self.subTest(empty=empty), preview_server(empty) as server:
                self.assertEqual(server.server_address[0], '127.0.0.1')
                self.assertIsNone(server.model)
                self.assertIsNone(server.config_path)
                self.assertFalse(server.release_channel)
                path = server.db
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    url = f'http://127.0.0.1:{server.server_port}/api/'
                    headers = {'Content-Type': 'application/json', 'X-Weibu-Session': server.token}

                    def get(route):
                        request = urllib.request.Request(url + route, headers=headers)
                        with urllib.request.urlopen(request, timeout=4) as response:
                            return json.load(response)

                    self.assertEqual(get('model-config'), {'configured': False, 'readOnly': True})
                    self.assertEqual(bool(get('state')['actions']), not empty)
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        urllib.request.urlopen(url + 'model-config', timeout=4)
                    self.assertEqual(exc.exception.code, 403)
                    for route in ('model-config', 'model-test', 'version-check'):
                        request = urllib.request.Request(url + route, b'{}', headers)
                        with self.assertRaises(urllib.error.HTTPError) as exc:
                            urllib.request.urlopen(request, timeout=4)
                        self.assertEqual(exc.exception.code, 403)
                finally:
                    server.shutdown()
                    worker.join(4)
            self.assertFalse(path.exists())
