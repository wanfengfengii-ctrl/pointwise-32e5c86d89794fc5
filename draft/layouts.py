from dataclasses import dataclass
from sqlite3 import Connection
from typing import Sequence


class InvalidSlot(ValueError):
    pass


class DraftNotFound(LookupError):
    pass


@dataclass(frozen=True)
class WorkingCell:
    slot: int
    piece: str
    color: str
    arrow: str


@dataclass(frozen=True)
class DraftView:
    id: int
    release_id: int
    version: int
    cells: tuple[WorkingCell, ...]


def initialize_working_strips(db: Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS working_strips (
            id INTEGER PRIMARY KEY,
            release_id INTEGER NOT NULL REFERENCES pattern_releases(id),
            version INTEGER NOT NULL CHECK (version > 0)
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS working_cells (
            draft_id INTEGER NOT NULL REFERENCES working_strips(id),
            slot INTEGER NOT NULL CHECK (slot > 0),
            piece TEXT NOT NULL,
            color TEXT NOT NULL,
            arrow TEXT NOT NULL CHECK (arrow IN ('L', 'R')),
            PRIMARY KEY (draft_id, slot),
            UNIQUE (draft_id, piece)
        )
    """)


def read_current_layout(db: Connection, draft_id: int) -> DraftView:
    head = db.execute("""
        SELECT release_id, version FROM working_strips WHERE id = ?
    """, (draft_id,)).fetchone()
    if head is None:
        raise DraftNotFound(f"找不到工作稿 {draft_id}")
    cells = db.execute("""
        SELECT slot, piece, color, arrow
        FROM working_cells WHERE draft_id = ? ORDER BY slot
    """, (draft_id,))
    return DraftView(draft_id, head[0], head[1], tuple(WorkingCell(*row) for row in cells))


def require_slot(cells: Sequence[WorkingCell], slot: int) -> WorkingCell:
    if type(slot) is not int or not 1 <= slot <= len(cells):
        raise InvalidSlot(f"台位须在 1 至 {len(cells)} 之间")
    return cells[slot - 1]
