from dataclasses import dataclass
from sqlite3 import Connection

from pattern.grid import InitialCell
from pattern.palette import Palette


@dataclass(frozen=True)
class PatternRelease:
    id: int
    palette: Palette
    cells: tuple[InitialCell, ...]


def initialize_releases(db: Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS pattern_releases (
            id INTEGER PRIMARY KEY
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS release_colors (
            release_id INTEGER NOT NULL REFERENCES pattern_releases(id),
            rank INTEGER NOT NULL CHECK (rank > 0),
            color TEXT NOT NULL,
            PRIMARY KEY (release_id, rank),
            UNIQUE (release_id, color)
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS initial_cells (
            release_id INTEGER NOT NULL REFERENCES pattern_releases(id),
            slot INTEGER NOT NULL CHECK (slot > 0),
            piece TEXT NOT NULL,
            color TEXT NOT NULL,
            arrow TEXT NOT NULL CHECK (arrow IN ('L', 'R')),
            source_mark TEXT NOT NULL,
            source_line INTEGER NOT NULL CHECK (source_line > 0),
            note TEXT NOT NULL,
            PRIMARY KEY (release_id, slot),
            UNIQUE (release_id, piece),
            FOREIGN KEY (release_id, color) REFERENCES release_colors(release_id, color)
        )
    """)


def insert_release(db: Connection, palette: Palette, cells: tuple[InitialCell, ...]) -> PatternRelease:
    release_id = db.execute("INSERT INTO pattern_releases DEFAULT VALUES").lastrowid
    db.executemany(
        "INSERT INTO release_colors (release_id, rank, color) VALUES (?, ?, ?)",
        ((release_id, rank, color) for rank, color in enumerate(palette.colors, start=1)),
    )
    db.executemany("""
        INSERT INTO initial_cells
            (release_id, slot, piece, color, arrow, source_mark, source_line, note)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        (release_id, cell.slot, cell.piece, cell.color, cell.arrow,
         cell.source_mark, cell.source_line, cell.note)
        for cell in cells
    ))
    return PatternRelease(release_id, palette, cells)


def find_release(db: Connection, release_id: int) -> PatternRelease | None:
    exists = db.execute("SELECT id FROM pattern_releases WHERE id = ?", (release_id,)).fetchone()
    if exists is None:
        return None
    colors = db.execute("""
        SELECT color FROM release_colors WHERE release_id = ? ORDER BY rank
    """, (release_id,))
    cells = db.execute("""
        SELECT piece, color, arrow, source_mark, source_line, note, slot
        FROM initial_cells WHERE release_id = ? ORDER BY slot
    """, (release_id,))
    return PatternRelease(
        release_id,
        Palette(tuple(row[0] for row in colors)),
        tuple(InitialCell(*row) for row in cells),
    )
