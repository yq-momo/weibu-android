"""Assemble the raw Web template once, before injecting a session token."""

from pathlib import Path


def render_source(root: Path | str) -> bytes:
    """Read the single maintained Web template from a repository root."""
    return (Path(root) / 'frontend/index.html').read_bytes()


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
