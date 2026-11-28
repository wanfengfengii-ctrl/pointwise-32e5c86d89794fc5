from dataclasses import dataclass
from html import escape
from urllib.parse import parse_qsl


class FormValueError(ValueError):
    pass


@dataclass(frozen=True)
class PageResponse:
    status: int
    html: str


def parse_form(body: bytes) -> dict[str, str]:
    try:
        pairs = parse_qsl(
            body.decode("utf-8"), keep_blank_values=True, strict_parsing=True,
            encoding="utf-8", errors="strict", max_num_fields=32,
        )
    except (ValueError, UnicodeError) as error:
        raise FormValueError("无法读取表单内容") from error
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise FormValueError("表单包含同名字段")
    return fields


def parse_integer_field(fields: dict[str, str], key: str, label: str) -> int:
    value = fields.get(key, "").strip()
    if not value.isascii() or not value.isdecimal():
        raise FormValueError(f"{label}须为正整数")
    digits = value.lstrip("0")
    if not digits or len(digits) > 19 or int(digits) > 2**63 - 1:
        raise FormValueError(f"{label}超出范围")
    return int(digits)


def h(value: object) -> str:
    return escape(str(value), quote=True)


def hidden_fields(**values: object) -> str:
    return "".join(
        f'<input type="hidden" name="{h(name)}" value="{h(value)}">'
        for name, value in values.items()
    )


SOURCE_HEADINGS = ("原稿标记", "原稿行", "针法批注")


def strip_row(cell, *, source=None, tail: str = "", **details: object) -> str:
    data = dict(slot=cell.slot, piece=cell.piece, color=cell.color, arrow=cell.arrow)
    if source is not None:
        source_fields = (source.source_mark, source.source_line, source.note)
        data.update(zip(("source_mark", "source_line", "note"), source_fields))
        tail = "".join(f"<td>{h(value)}</td>" for value in source_fields) + tail
    data.update(details)
    attributes = " ".join(f'data-{key.replace("_", "-")}="{h(value)}"' for key, value in data.items())
    arrow = {"L": "←", "R": "→"}[cell.arrow]
    return (
        f"<tr {attributes}><th scope=\"row\">{cell.slot}</th>"
        f"<td>{h(cell.piece)}</td><td>{h(cell.color)}</td><td>{arrow}</td>{tail}</tr>"
    )


def strip_table(rows, *extra_headings: str) -> str:
    headings = ("台位", "布片原号", "颜色", "方向", *extra_headings)
    header = "".join(f'<th scope="col">{h(label)}</th>' for label in headings)
    return f'<table><thead><tr>{header}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


_STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; }
body { max-width: 68rem; margin: auto; padding: 1.5rem; color: #202c28; background: #faf8f0; }
nav, .actions { display: flex; flex-wrap: wrap; gap: 1rem; align-items: baseline; }
a { color: #075f52; }
section { margin-block: 1.5rem; }
label { display: block; margin-block: .5rem; }
textarea { display: block; width: min(100%, 54rem); min-height: 8rem; }
button, input, select, textarea { font: inherit; }
button { padding: .3rem .65rem; }
table { border-collapse: collapse; width: 100%; margin-block: .75rem; }
th, td { border-bottom: 1px solid #cbcfc4; padding: .45rem; text-align: left; }
thead { background: #e5ebe1; }
.notice { background: #fff0cf; padding: .6rem; }
"""


def render_page(title: str, content: str, *, status: int = 200, message: str = "") -> PageResponse:
    notice = f'<p class="notice" role="status">{h(message)}</p>' if message else ""
    document = f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{h(title)} · 青槐织带校样台</title><style>{_STYLE}</style></head>
<body><nav aria-label="工作台"><a href="/">纹稿工作台</a><a href="/tickets">领样查询</a></nav>
<main><h1>{h(title)}</h1>{notice}{content}</main></body></html>'''
    return PageResponse(status, document)
