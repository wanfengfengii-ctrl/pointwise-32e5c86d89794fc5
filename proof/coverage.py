from dataclasses import dataclass
from typing import Iterable

from proof.approvals import Approval
from proof.sheets import ProofSheet


@dataclass(frozen=True)
class ProofCoverage:
    approved: tuple[Approval, ...]
    missing: tuple[int, ...]

    @property
    def complete(self) -> bool:
        return not self.missing


def summarize_coverage(sheet: ProofSheet, approvals: Iterable[Approval]) -> ProofCoverage:
    by_slot = {record.slot: record for record in approvals if record.sheet_id == sheet.id}
    approved = []
    missing = []
    for cell in sheet.cells:
        record = by_slot.get(cell.slot)
        if record is None:
            missing.append(cell.slot)
        else:
            approved.append(record)
    return ProofCoverage(tuple(approved), tuple(missing))
