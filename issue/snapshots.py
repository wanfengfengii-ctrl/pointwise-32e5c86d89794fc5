from dataclasses import dataclass
from sqlite3 import Connection

from issue.provenance import CellProvenance, resolve_cell_provenance
from proof.eligibility import SignableProof


@dataclass(frozen=True)
class SignedCell:
    slot: int
    piece: str
    color: str
    arrow: str
    provenance: CellProvenance


@dataclass(frozen=True)
class SignedSample:
    id: int | None
    release_id: int
    draft_id: int
    version: int
    sheet_id: int
    cells: tuple[SignedCell, ...]


def capture_sample(db: Connection, proof: SignableProof) -> SignedSample:
    sheet = proof.sheet
    assert sheet.id is not None
    provenance = resolve_cell_provenance(db, proof)
    cells = tuple(
        SignedCell(cell.slot, cell.piece, cell.color, cell.arrow, provenance[cell.slot])
        for cell in sheet.cells
    )
    return SignedSample(None, sheet.release_id, sheet.draft_id, sheet.version, sheet.id, cells)
