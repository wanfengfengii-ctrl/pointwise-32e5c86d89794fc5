from sqlite3 import Connection

from draft.opening import ReleaseNotFound, open_working_strip
from pattern.imports import InvalidPattern, load_pattern
from web.draft import draft_page
from web.forms import (SOURCE_HEADINGS, PageResponse, h, parse_integer_field,
                       render_page, strip_row, strip_table)


def _open_form(release_id: int | None = None) -> str:
    value = "" if release_id is None else str(release_id)
    return f'''<form id="open" action="/drafts" method="post">
<label>冻结纹稿号 <input name="release_id" inputmode="numeric" value="{value}"></label>
<button type="submit">开工作稿</button></form>'''


def intake_page(palette: str = "", rows: str = "", *, status: int = 200, message: str = "") -> PageResponse:
    content = f'''<section><h2>录入练习纹稿</h2>
<form id="load" action="/patterns" method="post">
<label>色卡 <input name="palette" value="{h(palette)}" placeholder="白,青,蓝,灰,红"></label>
<label for="rows">布片按台位逐行录入</label>
<p>每行依次填原号、色号、方向 L 或 R、原稿标记、原稿行号和针法批注，用 Tab 分隔。</p>
<textarea name="rows" id="rows" spellcheck="false">
{h(rows)}</textarea>
<button type="submit">冻结纹稿</button></form></section>
<section><h2>从已冻结纹稿开稿</h2>{_open_form()}</section>'''
    return render_page("织带纹稿", content, status=status, message=message)


def load_pattern_page(db: Connection, fields: dict[str, str]) -> PageResponse:
    palette = fields.get("palette", "")
    rows = fields.get("rows", "")
    try:
        release = load_pattern(db, palette, rows)
    except InvalidPattern as error:
        return intake_page(palette, rows, status=422, message=str(error))
    table = strip_table((strip_row(cell, source=cell) for cell in release.cells), *SOURCE_HEADINGS)
    colors = "、".join(release.palette.colors)
    body = f'''<section id="release" data-id="{release.id}">
<p>冻结纹稿号 {release.id} · 色卡 {h(colors)}</p>{table}{_open_form(release.id)}</section>'''
    return render_page("纹稿已冻结", body, status=201)


def open_strip_page(db: Connection, fields: dict[str, str]) -> PageResponse:
    release_id = parse_integer_field(fields, "release_id", "冻结纹稿号")
    try:
        opened = open_working_strip(db, release_id)
    except ReleaseNotFound as error:
        return render_page("找不到冻结纹稿", _open_form(release_id), status=404, message=str(error))
    return draft_page(db, opened.id, current=opened, status=201)
