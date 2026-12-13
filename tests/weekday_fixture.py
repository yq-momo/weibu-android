"""Build a disposable week under the same empty-seed checks as the other fixtures."""
from pathlib import Path
from preview_fixtures import build_fixture


def build_week(path: Path) -> dict:
    from preview.week import populate_week

    if path.exists():
        raise FileExistsError('Choose a new path for the disposable preview.')
    build_fixture(path, 'empty')
    return populate_week(path)
