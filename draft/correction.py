"""勘误样带的起样、翻段与补色、撤销重算。

勘误样带从一份普通工作稿的现稿起样，之后独立演进。为准许“撤销第一翻后如同只在
起样上做过第二翻”，样带另存起样布局和每一次成功事件；补色事件按受理当时的布片
原号记录，重算时颜色跟着布片走。样带固定只办两次翻段、至多撤销一次。
"""
from dataclasses import dataclass, replace
from sqlite3 import Connection

from draft.coloring import recolor_slot
from draft.layouts import DraftView, WorkingCell, require_slot
from draft.revisions import create_working_strip, require_current_version, save_next_layout
from draft.turns import turn_segment
from pattern.palette import require_color
from pattern.releases import find_release
from proof.correction_approvals import carry_valid_approvals


class CorrectionRefused(Exception):
    def __init__(self, current: DraftView, message: str):
        super().__init__(message)
        self.current = current


@dataclass(frozen=True)
class CorrectionState:
    draft_id: int
    source_draft_id: int
    source_version: int
    sealed: bool
    turns_done: int
    undo_done: bool


@dataclass(frozen=True)
class CorrectionEvent:
    seq: int
    kind: str
    first: int | None
    last: int | None
    piece: str | None
    color: str | None


def initialize_correction_strips(db: Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS correction_strips (
            draft_id INTEGER PRIMARY KEY REFERENCES working_strips(id),
            source_draft_id INTEGER NOT NULL REFERENCES working_strips(id),
            source_version INTEGER NOT NULL CHECK (source_version > 0),
            sealed INTEGER NOT NULL DEFAULT 0 CHECK (sealed IN (0, 1)),
            turns_done INTEGER NOT NULL DEFAULT 0 CHECK (turns_done >= 0),
            undo_done INTEGER NOT NULL DEFAULT 0 CHECK (undo_done IN (0, 1))
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS correction_start_cells (
            draft_id INTEGER NOT NULL REFERENCES working_strips(id),
            slot INTEGER NOT NULL CHECK (slot > 0),
            piece TEXT NOT NULL,
            color TEXT NOT NULL,
            arrow TEXT NOT NULL CHECK (arrow IN ('L', 'R')),
            PRIMARY KEY (draft_id, slot)
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS correction_events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            draft_id INTEGER NOT NULL REFERENCES working_strips(id),
            kind TEXT NOT NULL CHECK (kind IN ('turn', 'color')),
            first_slot INTEGER,
            last_slot INTEGER,
            piece TEXT,
            color TEXT
        )
    """)


def read_correction_state(db: Connection, draft_id: int) -> CorrectionState | None:
    row = db.execute("""
        SELECT draft_id, source_draft_id, source_version, sealed, turns_done, undo_done
        FROM correction_strips WHERE draft_id = ?
    """, (draft_id,)).fetchone()
    if row is None:
        return None
    return CorrectionState(row[0], row[1], row[2], bool(row[3]), row[4], bool(row[5]))


def is_correction_draft(db: Connection, draft_id: int) -> bool:
    return read_correction_state(db, draft_id) is not None


def is_sealed_correction(db: Connection, draft_id: int) -> bool:
    state = read_correction_state(db, draft_id)
    return state is not None and state.sealed


def seal_correction(db: Connection, draft_id: int) -> None:
    db.execute("UPDATE correction_strips SET sealed = 1 WHERE draft_id = ?", (draft_id,))


def read_start_cells(db: Connection, draft_id: int) -> tuple[WorkingCell, ...]:
    rows = db.execute("""
        SELECT slot, piece, color, arrow
        FROM correction_start_cells WHERE draft_id = ? ORDER BY slot
    """, (draft_id,))
    return tuple(WorkingCell(*row) for row in rows)


def _write_start_cells(db: Connection, draft_id: int, cells: tuple[WorkingCell, ...]) -> None:
    db.executemany("""
        INSERT INTO correction_start_cells (draft_id, slot, piece, color, arrow)
        VALUES (?, ?, ?, ?, ?)
    """, ((draft_id, cell.slot, cell.piece, cell.color, cell.arrow) for cell in cells))


def read_events(db: Connection, draft_id: int) -> tuple[CorrectionEvent, ...]:
    rows = db.execute("""
        SELECT seq, kind, first_slot, last_slot, piece, color
        FROM correction_events WHERE draft_id = ? ORDER BY seq
    """, (draft_id,))
    return tuple(CorrectionEvent(*row) for row in rows)


def _record_turn(db: Connection, draft_id: int, first: int, last: int) -> None:
    db.execute("""
        INSERT INTO correction_events (draft_id, kind, first_slot, last_slot)
        VALUES (?, 'turn', ?, ?)
    """, (draft_id, first, last))


def _record_color(db: Connection, draft_id: int, piece: str, color: str) -> None:
    db.execute("""
        INSERT INTO correction_events (draft_id, kind, piece, color)
        VALUES (?, 'color', ?, ?)
    """, (draft_id, piece, color))


def open_correction(db: Connection, source_draft_id: int, version: int) -> DraftView:
    current = require_current_version(db, source_draft_id, version)
    if read_correction_state(db, source_draft_id) is not None:
        raise CorrectionRefused(current, "勘误样带不能再另开勘误样带")
    opened = create_working_strip(db, current.release_id, current.cells)
    db.execute("""
        INSERT INTO correction_strips
            (draft_id, source_draft_id, source_version, sealed, turns_done, undo_done)
        VALUES (?, ?, ?, 0, 0, 0)
    """, (opened.id, source_draft_id, current.version))
    _write_start_cells(db, opened.id, current.cells)
    return opened


def _require_open(db: Connection, current: DraftView) -> CorrectionState:
    state = read_correction_state(db, current.id)
    if state is None:
        raise CorrectionRefused(current, "这不是勘误样带")
    if state.sealed:
        raise CorrectionRefused(current, "该勘误样带已签出，不能再编辑或核准")
    return state


def submit_correction_turn(db: Connection, draft_id: int, version: int,
                          first: int, last: int) -> DraftView:
    current = require_current_version(db, draft_id, version)
    state = _require_open(db, current)
    if state.turns_done >= 2:
        raise CorrectionRefused(current, "该勘误样带的两次翻段已办完")
    turned = turn_segment(current.cells, first, last)
    updated = save_next_layout(db, current, turned)
    carry_valid_approvals(db, draft_id, current.version, current.cells, updated.version, updated.cells)
    _record_turn(db, draft_id, first, last)
    db.execute("UPDATE correction_strips SET turns_done = turns_done + 1 WHERE draft_id = ?", (draft_id,))
    return updated


def submit_correction_color(db: Connection, draft_id: int, version: int,
                            slot: int, color: str) -> DraftView:
    current = require_current_version(db, draft_id, version)
    state = _require_open(db, current)
    release = find_release(db, current.release_id)
    if release is None:
        raise RuntimeError("工作稿缺少关联的冻结纹稿")
    cell = require_slot(current.cells, slot)
    accepted = require_color(release.palette, color)
    colored = recolor_slot(current.cells, release.palette, slot, accepted)
    updated = save_next_layout(db, current, colored)
    carry_valid_approvals(db, draft_id, current.version, current.cells, updated.version, updated.cells)
    _record_color(db, draft_id, cell.piece, accepted)
    return updated


def layout_after_undo(db: Connection, draft_id: int) -> tuple[WorkingCell, ...]:
    """起样 → 只做第二翻 → 按布片重上各笔补色。"""
    cells = read_start_cells(db, draft_id)
    events = read_events(db, draft_id)
    turns = [event for event in events if event.kind == "turn"]
    if len(turns) < 2:
        raise ValueError("尚未完成两次翻段，不能撤销第一翻")
    second = turns[1]
    assert second.first is not None and second.last is not None
    cells = turn_segment(cells, second.first, second.last)
    for event in events:
        if event.kind != "color":
            continue
        assert event.piece is not None and event.color is not None
        cells = _recolor_piece(cells, event.piece, event.color)
    return cells


def _recolor_piece(cells: tuple[WorkingCell, ...], piece: str, color: str) -> tuple[WorkingCell, ...]:
    for index, cell in enumerate(cells):
        if cell.piece == piece:
            return cells[:index] + (replace(cell, color=color),) + cells[index + 1:]
    raise KeyError(f"勘误样带里找不到布片 {piece}")


def undo_correction_turn(db: Connection, draft_id: int, version: int) -> DraftView:
    current = require_current_version(db, draft_id, version)
    state = _require_open(db, current)
    if state.undo_done:
        raise CorrectionRefused(current, "第一翻已经撤销过了")
    if state.turns_done < 2:
        raise CorrectionRefused(current, "尚未完成两次翻段，不能撤销第一翻")
    undone = layout_after_undo(db, draft_id)
    updated = save_next_layout(db, current, undone)
    carry_valid_approvals(db, draft_id, current.version, current.cells, updated.version, updated.cells)
    db.execute("UPDATE correction_strips SET undo_done = 1 WHERE draft_id = ?", (draft_id,))
    return updated
