from dataclasses import replace
from sqlite3 import Connection

from draft.layouts import DraftView, WorkingCell, read_current_layout


class DraftVersionConflict(Exception):
    def __init__(self, current: DraftView):
        super().__init__("工作稿已有新版")
        self.current = current


def _insert_cells(db: Connection, draft_id: int, cells: tuple[WorkingCell, ...]) -> None:
    db.executemany("""
        INSERT INTO working_cells (draft_id, slot, piece, color, arrow)
        VALUES (?, ?, ?, ?, ?)
    """, ((draft_id, cell.slot, cell.piece, cell.color, cell.arrow) for cell in cells))


def create_working_strip(db: Connection, release_id: int, cells: tuple[WorkingCell, ...]) -> DraftView:
    version = 1
    draft_id = db.execute("""
        INSERT INTO working_strips (release_id, version) VALUES (?, ?)
    """, (release_id, version)).lastrowid
    _insert_cells(db, draft_id, cells)
    return DraftView(draft_id, release_id, version, cells)


def require_current_version(db: Connection, draft_id: int, version: int) -> DraftView:
    current = read_current_layout(db, draft_id)
    if current.version != version:
        raise DraftVersionConflict(current)
    return current


def save_next_layout(db: Connection, current: DraftView, cells: tuple[WorkingCell, ...]) -> DraftView:
    next_version = current.version + 1
    updated = db.execute("""
        UPDATE working_strips SET version = ? WHERE id = ? AND version = ?
    """, (next_version, current.id, current.version))
    if updated.rowcount != 1:
        raise DraftVersionConflict(read_current_layout(db, current.id))
    db.execute("DELETE FROM working_cells WHERE draft_id = ?", (current.id,))
    _insert_cells(db, current.id, cells)
    return replace(current, version=next_version, cells=cells)
