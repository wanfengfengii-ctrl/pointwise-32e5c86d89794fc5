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
    # 传入的核准已由调用方按校样或按稿版范围取得；这里按台位归并。
    by_slot = {record.slot: record for record in approvals}
    approved = []
    missing = []
    for cell in sheet.cells:
        record = by_slot.get(cell.slot)
        if record is None:
            missing.append(cell.slot)
        else:
            approved.append(record)
    return ProofCoverage(tuple(approved), tuple(missing))
