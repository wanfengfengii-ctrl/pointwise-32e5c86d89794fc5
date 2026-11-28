from contextlib import closing, contextmanager
from os import PathLike
import sqlite3
from typing import Iterator

from draft.correction import initialize_correction_strips
from draft.layouts import initialize_working_strips
from issue.records import initialize_ticket_store
from pattern.releases import initialize_releases
from proof.approvals import initialize_approvals
from proof.correction_approvals import initialize_correction_approvals
from proof.sheets import initialize_proof_sheets


@contextmanager
def request_transaction(path: str | PathLike[str], *, write: bool = True) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, isolation_level=None, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise


def initialize_database(path: str | PathLike[str]) -> None:
    with request_transaction(path) as db:
        initialize_releases(db)
        initialize_working_strips(db)
        initialize_proof_sheets(db)
        initialize_approvals(db)
        initialize_correction_strips(db)
        initialize_correction_approvals(db)
        initialize_ticket_store(db)
