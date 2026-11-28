from sqlite3 import Connection

from draft.layouts import DraftView, WorkingCell
from draft.revisions import create_working_strip
from pattern.releases import find_release


class ReleaseNotFound(LookupError):
    pass


def open_working_strip(db: Connection, release_id: int) -> DraftView:
    release = find_release(db, release_id)
    if release is None:
        raise ReleaseNotFound(f"找不到纹稿 {release_id}")
    cells = tuple(
        WorkingCell(cell.slot, cell.piece, cell.color, cell.arrow)
        for cell in release.cells
    )
    return create_working_strip(db, release.id, cells)
