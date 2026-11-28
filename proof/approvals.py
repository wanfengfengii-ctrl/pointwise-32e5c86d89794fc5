from dataclasses import dataclass
from sqlite3 import Connection

from draft.layouts import require_slot
from proof.sheets import ProofSheet, project_current_sheet


@dataclass(frozen=True)
class Approval:
    id: int
    sheet_id: int
    slot: int


class StaleProof(Exception):
    def __init__(self, current: ProofSheet):
        super().__init__("所见校样已过期或不属于这个工作稿")
        self.current = current


def initialize_approvals(db: Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS approvals (
            id INTEGER PRIMARY KEY,
            sheet_id INTEGER NOT NULL,
            slot INTEGER NOT NULL,
            UNIQUE (sheet_id, slot),
            FOREIGN KEY (sheet_id, slot) REFERENCES proof_cells(sheet_id, slot)
        )
    """)


def list_approvals(db: Connection, sheet_id: int | None) -> tuple[Approval, ...]:
    if sheet_id is None:
        return ()
    rows = db.execute("""
        SELECT id, sheet_id, slot FROM approvals WHERE sheet_id = ? ORDER BY slot
    """, (sheet_id,))
    return tuple(Approval(*row) for row in rows)


def approve_slot(db: Connection, draft_id: int, sheet_id: int, slot: int) -> Approval:
    current = project_current_sheet(db, draft_id)
    if current.id is None or current.id != sheet_id:
        raise StaleProof(current)
    require_slot(current.cells, slot)
    db.execute("""
        INSERT INTO approvals (sheet_id, slot) VALUES (?, ?)
        ON CONFLICT (sheet_id, slot) DO NOTHING
    """, (sheet_id, slot))
    row = db.execute("""
        SELECT id, sheet_id, slot FROM approvals WHERE sheet_id = ? AND slot = ?
    """, (sheet_id, slot)).fetchone()
    return Approval(*row)


def record_sheet_approval(db: Connection, sheet_id: int, slot: int) -> Approval:
    """在指定校样格上登记核准；同一格重复办理保留首次核准号。"""
    db.execute("""
        INSERT INTO approvals (sheet_id, slot) VALUES (?, ?)
        ON CONFLICT (sheet_id, slot) DO NOTHING
    """, (sheet_id, slot))
    row = db.execute("""
        SELECT id, sheet_id, slot FROM approvals WHERE sheet_id = ? AND slot = ?
    """, (sheet_id, slot)).fetchone()
    return Approval(*row)
