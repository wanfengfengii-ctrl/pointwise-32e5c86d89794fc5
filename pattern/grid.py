from dataclasses import dataclass
from typing import Iterable


class DuplicatePieceNumber(ValueError):
    pass


@dataclass(frozen=True)
class PatternRow:
    piece: str
    color: str
    arrow: str
    source_mark: str
    source_line: int
    note: str


@dataclass(frozen=True)
class InitialCell(PatternRow):
    slot: int


def assign_slots(rows: Iterable[PatternRow]) -> tuple[InitialCell, ...]:
    occupied_numbers: set[str] = set()
    cells = []
    for slot, row in enumerate(rows, start=1):
        if row.piece in occupied_numbers:
            raise DuplicatePieceNumber(f"布片原号重复 {row.piece}")
        occupied_numbers.add(row.piece)
        cells.append(InitialCell(
            piece=row.piece,
            color=row.color,
            arrow=row.arrow,
            source_mark=row.source_mark,
            source_line=row.source_line,
            note=row.note,
            slot=slot,
        ))
    return tuple(cells)
