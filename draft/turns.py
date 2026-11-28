from dataclasses import replace
from sqlite3 import Connection

from draft.layouts import DraftView, WorkingCell
from draft.revisions import require_current_version, save_next_layout


class InvalidInterval(ValueError):
    pass


def turn_segment(cells: tuple[WorkingCell, ...], first: int, last: int) -> tuple[WorkingCell, ...]:
    if type(first) is not int or type(last) is not int or not 1 <= first <= last <= len(cells):
        raise InvalidInterval(f"翻段须满足 1 ≤ 首格 ≤ 末格 ≤ {len(cells)}")
    start = first - 1
    segment = tuple(
        replace(cell, slot=slot, arrow="L" if cell.arrow == "R" else "R")
        for slot, cell in enumerate(reversed(cells[start:last]), start=first)
    )
    return cells[:start] + segment + cells[last:]


def submit_turn(db: Connection, draft_id: int, version: int, first: int, last: int) -> DraftView:
    current = require_current_version(db, draft_id, version)
    turned = turn_segment(current.cells, first, last)
    return save_next_layout(db, current, turned)
