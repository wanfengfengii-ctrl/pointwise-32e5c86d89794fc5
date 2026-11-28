from sqlite3 import Connection

from issue.records import find_ticket
from issue.snapshots import SignedSample


class TicketNotFound(LookupError):
    pass


def read_signed_sample(db: Connection, ticket_id: int) -> SignedSample:
    sample = find_ticket(db, ticket_id)
    if sample is None:
        raise TicketNotFound(f"找不到领样单 {ticket_id}")
    return sample
