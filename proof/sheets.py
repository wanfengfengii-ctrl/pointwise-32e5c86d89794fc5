from dataclasses import dataclass, replace
from sqlite3 import Connection

from draft.layouts import WorkingCell, read_current_layout


@dataclass(frozen=True)
class ProofSheet:
    id: int | None
    draft_id: int
    release_id: int
    version: int
    cells: tuple[WorkingCell, ...]


def initialize_proof_sheets(db: Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS proof_sheets (
            id INTEGER PRIMARY KEY,
            draft_id INTEGER NOT NULL REFERENCES working_strips(id),
            version INTEGER NOT NULL CHECK (version > 0),
            UNIQUE (draft_id, version)
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS proof_cells (
            sheet_id INTEGER NOT NULL REFERENCES proof_sheets(id),
            slot INTEGER NOT NULL CHECK (slot > 0),
            piece TEXT NOT NULL,
            color TEXT NOT NULL,
            arrow TEXT NOT NULL CHECK (arrow IN ('L', 'R')),
            PRIMARY KEY (sheet_id, slot)
        )
    """)


def read_proof_sheet(db: Connection, sheet_id: int) -> ProofSheet | None:
    head = db.execute("""
        SELECT sheet.draft_id, draft.release_id, sheet.version
        FROM proof_sheets AS sheet
        JOIN working_strips AS draft ON draft.id = sheet.draft_id
        WHERE sheet.id = ?
    """, (sheet_id,)).fetchone()
    if head is None:
        return None
    cells = db.execute("""
        SELECT slot, piece, color, arrow
        FROM proof_cells WHERE sheet_id = ? ORDER BY slot
    """, (sheet_id,))
    return ProofSheet(sheet_id, head[0], head[1], head[2], tuple(WorkingCell(*row) for row in cells))


def project_current_sheet(db: Connection, draft_id: int) -> ProofSheet:
    draft = read_current_layout(db, draft_id)
    existing = db.execute("""
        SELECT id FROM proof_sheets WHERE draft_id = ? AND version = ?
    """, (draft.id, draft.version)).fetchone()
    if existing is None:
        return ProofSheet(None, draft.id, draft.release_id, draft.version, draft.cells)
    sheet = read_proof_sheet(db, existing[0])
    assert sheet is not None
    return sheet


def find_proof_sheet_for_version(db: Connection, draft_id: int, version: int) -> ProofSheet | None:
    row = db.execute("""
        SELECT id FROM proof_sheets WHERE draft_id = ? AND version = ?
    """, (draft_id, version)).fetchone()
    return None if row is None else read_proof_sheet(db, row[0])


def get_or_create_current_sheet(db: Connection, draft_id: int) -> ProofSheet:
    sheet = project_current_sheet(db, draft_id)
    if sheet.id is not None:
        return sheet
    sheet_id = db.execute("""
        INSERT INTO proof_sheets (draft_id, version) VALUES (?, ?)
    """, (sheet.draft_id, sheet.version)).lastrowid
    db.executemany("""
        INSERT INTO proof_cells (sheet_id, slot, piece, color, arrow)
        VALUES (?, ?, ?, ?, ?)
    """, ((sheet_id, cell.slot, cell.piece, cell.color, cell.arrow) for cell in sheet.cells))
    return replace(sheet, id=sheet_id)
