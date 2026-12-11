"""Assemble the raw Web template once, before injecting a session token."""


def assemble_page(template: bytes, queue: bytes) -> bytes:
    if template.count(b'</body>') != 1:
        raise ValueError('expected exactly one </body> in the Web template')
    if not queue.strip() or queue in template:
        raise ValueError('expected one separate queue script')
    return template.replace(b'</body>', b'<script>' + queue + b'</script></body>')
