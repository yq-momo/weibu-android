"""Android preview only. The candidate and release APKs do not package this source set."""
import shutil
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

from gateway import init_db
from seed_guard import require_empty_seed
from server import Handler, make_server

_server = None
_start_lock = threading.Lock()


class DemoHandler(Handler):
    def do_GET(self):
        if urlsplit(self.path).path == '/api/model-config':
            if not self.authorized():
                return self.reply(403, {'error': 'session required'})
            return self.reply(200, {'configured': False, 'readOnly': True})
        return super().do_GET()

    def do_POST(self):
        if urlsplit(self.path).path in {'/api/model-config', '/api/model-test', '/api/version-check', '/api/update'}:
            return self.reject_post(403, {'error': 'disabled in offline preview'})
        return super().do_POST()


def prepare_demo(seed: Path, destination: Path):
    """Only the very first launch starts a new week. Restarts keep the user's changes."""
    if destination.exists():
        return
    if __package__:
        from .week import populate_week
    else:  # Android loads the preview source set as a flat Chaquopy module.
        from week import populate_week
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        database = Path(folder) / 'examples.sqlite'
        shutil.copyfile(seed, database)
        require_empty_seed(database)
        init_db(database)
        populate_week(database)
        database.rename(destination)


def start_local(seed, _config, html_path, version_name, version_code, _channel, *_unused):
    global _server
    with _start_lock:
        if _server is None:
            db = Path(seed).with_name('preview-week.sqlite')
            prepare_demo(Path(seed), db)
            instance = make_server(db, model=None, config_path=None, html_path=html_path,
                                   version_name=version_name, version_code=version_code,
                                   release_channel='')
            instance.RequestHandlerClass = DemoHandler
            _server = instance
            threading.Thread(target=instance.serve_forever, daemon=True).start()
        return f'http://127.0.0.1:{_server.server_port}/?session={_server.token}'
