from sqlite3 import Connection

from issue.records import insert_ticket
from issue.snapshots import SignedSample, capture_sample
from proof.eligibility import require_signable_proof


def sign_sample(db: Connection, draft_id: int, sheet_id: int) -> SignedSample:
    proof = require_signable_proof(db, draft_id, sheet_id)
    sample = capture_sample(db, proof)
    return insert_ticket(db, sample)
