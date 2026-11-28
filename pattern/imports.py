from sqlite3 import Connection

from pattern.grid import PatternRow, assign_slots
from pattern.palette import build_palette, require_color
from pattern.releases import PatternRelease, insert_release


class InvalidPattern(ValueError):
    pass


def parse_pattern_rows(text: str) -> tuple[PatternRow, ...]:
    rows = []
    for input_line, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        fields = tuple(value.strip() for value in raw.split("\t", maxsplit=5))
        if len(fields) != 6 or not all(fields):
            raise InvalidPattern(f"录入第 {input_line} 行需要六项非空字段")
        piece, color, arrow, source_mark, line, note = fields
        if arrow not in ("L", "R"):
            raise InvalidPattern(f"录入第 {input_line} 行的方向须为 L 或 R")
        if not line.isascii() or not line.isdecimal():
            raise InvalidPattern(f"录入第 {input_line} 行的原稿行号须为正整数")
        try:
            source_line = int(line)
        except ValueError as error:
            raise InvalidPattern(f"录入第 {input_line} 行的原稿行号过大") from error
        if not 1 <= source_line <= 2**63 - 1:
            raise InvalidPattern(f"录入第 {input_line} 行的原稿行号超出范围")
        rows.append(PatternRow(piece, color, arrow, source_mark, source_line, note))
    if not rows:
        raise InvalidPattern("纹稿至少需要一片布片")
    return tuple(rows)


def load_pattern(db: Connection, palette_text: str, rows_text: str) -> PatternRelease:
    rows = parse_pattern_rows(rows_text)
    try:
        palette = build_palette(palette_text)
        cells = assign_slots(rows)
        for cell in cells:
            require_color(palette, cell.color)
    except ValueError as error:
        raise InvalidPattern(str(error)) from error
    return insert_release(db, palette, cells)
