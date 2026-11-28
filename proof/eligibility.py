from dataclasses import dataclass
from sqlite3 import Connection

from draft.correction import is_correction_draft
from proof.approvals import Approval, list_approvals
from proof.correction_approvals import is_sealed_draft, list_valid_approvals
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


def coverage_approvals(db: Connection, sheet: ProofSheet) -> tuple[Approval, ...]:
    """当前稿版用于判定欠核的有效核准。

    勘误样带使用随稿版保留的有效核准；普通工作稿仍只看当前校样上的核准。
    """
    if sheet.id is not None and is_correction_draft(db, sheet.draft_id):
        return list_valid_approvals(db, sheet.draft_id, sheet.version)
    return list_approvals(db, sheet.id)


def require_signable_proof(db: Connection, draft_id: int, sheet_id: int) -> SignableProof:
    current = project_current_sheet(db, draft_id)
    if current.id is None or current.id != sheet_id:
        raise SignConflict(current, "请使用这个工作稿的当前校样签出")
    if is_sealed_draft(db, draft_id):
        raise SignConflict(current, "该勘误样带已签出，不能再签出")
    approvals = coverage_approvals(db, current)
    coverage = summarize_coverage(current, approvals)
    if not coverage.complete:
        slots = "、".join(map(str, coverage.missing))
        raise SignConflict(current, f"签出前须复核欠核台位 {slots}", coverage.missing)
    return SignableProof(current, coverage.approved)
