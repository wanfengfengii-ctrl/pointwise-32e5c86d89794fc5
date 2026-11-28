from dataclasses import dataclass
from sqlite3 import Connection

from pattern.releases import find_release
from proof.eligibility import SignableProof


@dataclass(frozen=True)
class CellProvenance:
    source_mark: str
    source_line: int
    note: str
    approval_id: int
    approval_sheet_id: int


def resolve_cell_provenance(db: Connection, proof: SignableProof) -> dict[int, CellProvenance]:
    release = find_release(db, proof.sheet.release_id)
    if release is None:
        raise RuntimeError("校样缺少关联的冻结纹稿")
    original_by_piece = {cell.piece: cell for cell in release.cells}
    approval_by_slot = {approval.slot: approval for approval in proof.approvals}
    provenance = {}
    for cell in proof.sheet.cells:
        original = original_by_piece[cell.piece]
        approval = approval_by_slot[cell.slot]
        provenance[cell.slot] = CellProvenance(
            source_mark=original.source_mark,
            source_line=original.source_line,
            note=original.note,
            approval_id=approval.id,
            approval_sheet_id=approval.sheet_id,
        )
    return provenance
