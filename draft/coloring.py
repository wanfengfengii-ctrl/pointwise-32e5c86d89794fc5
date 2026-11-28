from dataclasses import replace
from sqlite3 import Connection

from draft.layouts import DraftView, WorkingCell, require_slot
from draft.revisions import require_current_version, save_next_layout
from pattern.palette import Palette, require_color
from pattern.releases import find_release


def recolor_slot(cells: tuple[WorkingCell, ...], palette: Palette, slot: int, color: str) -> tuple[WorkingCell, ...]:
    current = require_slot(cells, slot)
    colored = replace(current, color=require_color(palette, color))
    return cells[:slot - 1] + (colored,) + cells[slot:]


def submit_color(db: Connection, draft_id: int, version: int, slot: int, color: str) -> DraftView:
    current = require_current_version(db, draft_id, version)
    release = find_release(db, current.release_id)
    if release is None:
        raise RuntimeError("工作稿缺少关联的冻结纹稿")
    colored = recolor_slot(current.cells, release.palette, slot, color)
    return save_next_layout(db, current, colored)
