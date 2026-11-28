"""有效核准的跨版保留，以及勘误样带上的旧校样受理。

普通工作稿仍以单张校样为准。勘误样带因为试点的翻段、补色和撤销会推进稿版，
所以把“当前有效的核准”单独记在稿版上：勘误前后同一台位的所见三项完全未变时，
原来的核准引用可以保留；否则在新版里失效。失效后的核准不会因为样式随后复现
而自动恢复，复核员可以显式再次提交当时所审的那张校样来重新办理。
"""
from sqlite3 import Connection

from draft.layouts import require_slot
from proof.approvals import Approval, record_sheet_approval
from proof.sheets import ProofSheet, project_current_sheet, read_proof_sheet


class CorrectionProofRefused(Exception):
    def __init__(self, current: ProofSheet, message: str):
        super().__init__(message)
        self.current = current


class CorrectionProofSealed(Exception):
    def __init__(self, current: ProofSheet):
        super().__init__("该勘误样带已签出，不能再编辑或核准")
        self.current = current


def initialize_correction_approvals(db: Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS correction_valid_approvals (
            draft_id INTEGER NOT NULL REFERENCES working_strips(id),
            version INTEGER NOT NULL,
            slot INTEGER NOT NULL CHECK (slot > 0),
            approval_id INTEGER NOT NULL REFERENCES approvals(id),
            PRIMARY KEY (draft_id, version, slot)
        )
    """)


def is_sealed_draft(db: Connection, draft_id: int) -> bool:
    row = db.execute(
        "SELECT sealed FROM correction_strips WHERE draft_id = ?", (draft_id,)
    ).fetchone()
    return row is not None and bool(row[0])


def list_valid_approvals(db: Connection, draft_id: int, version: int) -> tuple[Approval, ...]:
    rows = db.execute("""
        SELECT a.id, a.sheet_id, a.slot
        FROM correction_valid_approvals AS valid
        JOIN approvals AS a ON a.id = valid.approval_id
        WHERE valid.draft_id = ? AND valid.version = ?
        ORDER BY valid.slot
    """, (draft_id, version))
    return tuple(Approval(*row) for row in rows)


def find_valid_approval(db: Connection, draft_id: int, version: int, slot: int) -> Approval | None:
    row = db.execute("""
        SELECT a.id, a.sheet_id, a.slot
        FROM correction_valid_approvals AS valid
        JOIN approvals AS a ON a.id = valid.approval_id
        WHERE valid.draft_id = ? AND valid.version = ? AND valid.slot = ?
    """, (draft_id, version, slot)).fetchone()
    return None if row is None else Approval(*row)


def record_valid_approval(db: Connection, draft_id: int, version: int, slot: int, approval_id: int) -> None:
    db.execute("""
        INSERT OR IGNORE INTO correction_valid_approvals (draft_id, version, slot, approval_id)
        VALUES (?, ?, ?, ?)
    """, (draft_id, version, slot, approval_id))


def carry_valid_approvals(db: Connection, draft_id: int, from_version: int,
                          from_cells, to_version: int, to_cells) -> None:
    """把勘误前后同台位所见三项全未变的有效核准带到新版。"""
    previous = {approval.slot: approval.id
                for approval in list_valid_approvals(db, draft_id, from_version)}
    if not previous:
        return
    before_by_slot = {cell.slot: cell for cell in from_cells}
    for cell in to_cells:
        before = before_by_slot.get(cell.slot)
        if before is None or (before.piece, before.color, before.arrow) != (
                cell.piece, cell.color, cell.arrow):
            continue
        approval_id = previous.get(cell.slot)
        if approval_id is not None:
            record_valid_approval(db, draft_id, to_version, cell.slot, approval_id)


def approve_correction_slot(db: Connection, draft_id: int, sheet_id: int, slot: int) -> Approval:
    current = project_current_sheet(db, draft_id)
    if is_sealed_draft(db, draft_id):
        raise CorrectionProofSealed(current)
    reviewed = read_proof_sheet(db, sheet_id)
    if reviewed is None or reviewed.draft_id != draft_id:
        raise CorrectionProofRefused(current, "请使用这个勘误样带自己的校样")
    current_cell = require_slot(current.cells, slot)
    reviewed_cell = require_slot(reviewed.cells, slot)
    if (reviewed_cell.piece, reviewed_cell.color, reviewed_cell.arrow) != (
            current_cell.piece, current_cell.color, current_cell.arrow):
        raise CorrectionProofRefused(current, "所审校样格与现稿所见不同")
    existing = find_valid_approval(db, draft_id, current.version, slot)
    if existing is not None:
        return existing
    approval = record_sheet_approval(db, sheet_id, slot)
    record_valid_approval(db, draft_id, current.version, slot, approval.id)
    return approval
