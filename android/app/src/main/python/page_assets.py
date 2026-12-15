"""Build one offline page from ordered frontend sources, without a Node build."""

import base64
import re
from pathlib import Path


def read_template(root: Path | str) -> bytes:
    return (Path(root) / 'frontend/index.html').read_bytes()


_INCLUDE = re.compile(rb'<!-- include: ([a-z0-9/-]+\.(?:css|js)) -->')
_ASSET = re.compile(rb'@asset\(([a-z0-9-]+\.(?:ttf|woff2|webp))\)')
_MIME = {'.ttf': b'font/ttf', '.woff2': b'font/woff2', '.webp': b'image/webp'}


def render_source(root: Path | str) -> bytes:
    """Resolve local parts in template order. Legacy clients omit the queue."""
    frontend = Path(root) / 'frontend'
    seen = set()

    def include(match):
        name = match[1].decode('ascii')
        if name in seen or name.startswith('/'):
            raise ValueError(f'invalid or repeated frontend include: {name}')
        seen.add(name)
        source = (frontend / name).read_bytes()
        if not source.strip():
            raise ValueError(f'empty frontend source: {name}')
        return source

    def embed(match):
        path = frontend / 'assets' / match[1].decode('ascii')
        data = path.read_bytes()
        if not data:
            raise ValueError(f'empty frontend asset: {path.name}')
        return b'data:' + _MIME[path.suffix] + b';base64,' + base64.b64encode(data)

    page = _ASSET.sub(embed, _INCLUDE.sub(include, read_template(root)))
    if b'<!-- include:' in page or b'@asset(' in page:
        raise ValueError('unresolved frontend dependency')
    return page


def assemble_page(template: bytes, queue: bytes) -> bytes:
    if template.count(b'</body>') != 1:
        raise ValueError('expected exactly one </body> in the Web template')
    if not queue.strip() or queue in template:
        raise ValueError('expected one separate queue script')
    return template.replace(b'</body>', b'<script>' + queue + b'</script></body>')


def render_page(root: Path | str) -> bytes:
    """Read the source template and queue script, then inject the queue once."""
    root = Path(root)
    queue = (root / 'modules/chat_queue_ui.js').read_bytes()
    return assemble_page(render_source(root), queue)
