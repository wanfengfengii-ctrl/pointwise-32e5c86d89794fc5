from dataclasses import replace
from sqlite3 import Connection

from issue.provenance import CellProvenance
from issue.snapshots import SignedCell, SignedSample


def initialize_ticket_store(db: Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS sample_tickets (
            id INTEGER PRIMARY KEY,
            release_id INTEGER NOT NULL REFERENCES pattern_releases(id),
            draft_id INTEGER NOT NULL REFERENCES working_strips(id),
            version INTEGER NOT NULL CHECK (version > 0),
            sheet_id INTEGER NOT NULL REFERENCES proof_sheets(id)
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS sample_cells (
            ticket_id INTEGER NOT NULL REFERENCES sample_tickets(id),
            slot INTEGER NOT NULL CHECK (slot > 0),
            piece TEXT NOT NULL,
            color TEXT NOT NULL,
            arrow TEXT NOT NULL CHECK (arrow IN ('L', 'R')),
            source_mark TEXT NOT NULL,
            source_line INTEGER NOT NULL CHECK (source_line > 0),
            note TEXT NOT NULL,
            approval_id INTEGER NOT NULL REFERENCES approvals(id),
            approval_sheet_id INTEGER NOT NULL REFERENCES proof_sheets(id),
            PRIMARY KEY (ticket_id, slot)
        )
    """)


def insert_ticket(db: Connection, sample: SignedSample) -> SignedSample:
    ticket_id = db.execute("""
        INSERT INTO sample_tickets (release_id, draft_id, version, sheet_id) VALUES (?, ?, ?, ?)
    """, (sample.release_id, sample.draft_id, sample.version, sample.sheet_id)).lastrowid
    db.executemany("""
        INSERT INTO sample_cells (
            ticket_id, slot, piece, color, arrow, source_mark, source_line, note,
            approval_id, approval_sheet_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        (ticket_id, cell.slot, cell.piece, cell.color, cell.arrow,
         cell.provenance.source_mark, cell.provenance.source_line, cell.provenance.note,
         cell.provenance.approval_id, cell.provenance.approval_sheet_id)
        for cell in sample.cells
    ))
    return replace(sample, id=ticket_id)


def find_ticket(db: Connection, ticket_id: int) -> SignedSample | None:
    head = db.execute("""
        SELECT release_id, draft_id, version, sheet_id FROM sample_tickets WHERE id = ?
    """, (ticket_id,)).fetchone()
    if head is None:
        return None
    rows = db.execute("""
        SELECT slot, piece, color, arrow, source_mark, source_line, note,
               approval_id, approval_sheet_id
        FROM sample_cells WHERE ticket_id = ? ORDER BY slot
    """, (ticket_id,))
    cells = tuple(SignedCell(*row[:4], CellProvenance(*row[4:])) for row in rows)
    return SignedSample(ticket_id, *head, cells)
