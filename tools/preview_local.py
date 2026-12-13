"""A disposable loopback preview with no keys, external provider or release feed."""

import argparse
import sys
import tempfile
import threading
import webbrowser
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'modules'), str(ROOT / 'tests')]

from preview.preview_runtime import DemoHandler
from preview_fixtures import build_fixture
from server import make_server
from weekday_fixture import build_week


@contextmanager
def preview_server(empty=False):
    # No --db, --host or --config options. Only a new file in this temporary folder.
    with tempfile.TemporaryDirectory(prefix='weibu-local-') as folder:
        database = Path(folder) / 'examples.sqlite'
        if empty:
            build_fixture(database, 'empty')
        else:
            build_week(database)
        server = make_server(database, model=None, config_path=None, release_channel='')
        server.RequestHandlerClass = DemoHandler
        try:
            yield server
        finally:
            server.server_close()


def open_browser_preview(server, url):
    """Serve before the browser starts and close the temporary session on Enter."""
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        if not webbrowser.open(url):
            print(url, flush=True)
        input('在此窗口按回车键可结束预览并清理临时数据库。')
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        server.shutdown()
        worker.join()


def main():
    parser = argparse.ArgumentParser(description='启动临时的微步本机预览')
    parser.add_argument('--open', action='store_true', help='在默认浏览器打开预览')
    parser.add_argument('--empty', action='store_true', help='从空种子开始')
    args = parser.parse_args()
    with preview_server(args.empty) as server:
        url = f'http://127.0.0.1:{server.server_port}/?session={server.token}'
        print('微步 · 本机预览    离线体验，不连接模型。')
        print('只使用虚构数据。请勿分享本机地址。', flush=True)
        if args.open:
            return open_browser_preview(server, url)
        print('按 Ctrl+C 结束并清理临时数据库。')
        print(url, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
