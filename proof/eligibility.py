from dataclasses import dataclass
from sqlite3 import Connection

from proof.approvals import Approval, list_approvals
from proof.coverage import summarize_coverage
from proof.sheets import ProofSheet, project_current_sheet


@dataclass(frozen=True)
class SignableProof:
    sheet: ProofSheet
    approvals: tuple[Approval, ...]


class SignConflict(Exception):
    def __init__(self, current: ProofSheet, message: str, missing: tuple[int, ...] = ()):
        super().__init__(message)
        self.current = current
        self.missing = missing


def require_signable_proof(db: Connection, draft_id: int, sheet_id: int) -> SignableProof:
    current = project_current_sheet(db, draft_id)
    if current.id is None or current.id != sheet_id:
        raise SignConflict(current, "请使用这个工作稿的当前校样签出")
    coverage = summarize_coverage(current, list_approvals(db, sheet_id))
    if not coverage.complete:
        slots = "、".join(map(str, coverage.missing))
        raise SignConflict(current, f"签出前须复核欠核台位 {slots}", coverage.missing)
    return SignableProof(current, coverage.approved)
