from sqlite3 import Connection

from draft.coloring import submit_color
from draft.correction import (CorrectionRefused, open_correction, read_correction_state,
                              submit_correction_color, submit_correction_turn, undo_correction_turn)
from draft.layouts import DraftView, InvalidSlot, read_current_layout
from draft.revisions import DraftVersionConflict
from draft.turns import InvalidInterval, submit_turn
from pattern.palette import UnknownColor
from pattern.releases import find_release
from web.forms import (SOURCE_HEADINGS, FormValueError, PageResponse, h, hidden_fields,
                       parse_integer_field, render_page, strip_row, strip_table)


def draft_page(db: Connection, draft_id: int, *, current: DraftView | None = None,
               status: int = 200, message: str = "") -> PageResponse:
    draft = current if current is not None else read_current_layout(db, draft_id)
    release = find_release(db, draft.release_id)
    if release is None:
        raise RuntimeError("工作稿缺少关联的冻结纹稿")
    originals = {cell.piece: cell for cell in release.cells}
    table = strip_table(
        (strip_row(cell, source=originals[cell.piece]) for cell in draft.cells),
        *SOURCE_HEADINGS,
    )
    options = "".join(f'<option value="{h(color)}">{h(color)}</option>' for color in release.palette.colors)
    base = f"/drafts/{draft.id}"
    version_field = hidden_fields(version=draft.version)
    slots = len(draft.cells)
    state = read_correction_state(db, draft.id)
    marker = ""
    if state is not None:
        marker = (f' · 勘误样带（来自工作稿 {state.source_draft_id} 第 {state.source_version} 版，'
                  f'已翻段 {state.turns_done}/2，{"已撤销第一翻" if state.undo_done else "未撤销"}）')
        if state.sealed:
            marker += " · 已签出封稿"
    if state is not None and state.sealed:
        actions = "<p>该勘误样带已签出，编辑与核准均已结束。</p>"
    else:
        undo_form = ""
        if state is not None:
            undo_form = f'''<form id="undo-turn" method="post" action="{base}/undo-turn">{version_field}
<button type="submit">撤销第一翻</button></form>'''
        correction_form = ""
        if state is None:
            correction_form = f'''<form id="correction" method="post" action="{base}/correction">{version_field}
<button type="submit">另开勘误样带</button></form>'''
        actions = f'''<div class="actions">
<form id="turn" method="post" action="{base}/turn">{version_field}
<label>翻段首格 <input name="first" type="number" value="1" min="1" max="{slots}"></label>
<label>翻段末格 <input name="last" type="number" value="1" min="1" max="{slots}"></label>
<button type="submit">翻段</button></form>
<form id="color" method="post" action="{base}/color">{version_field}
<label>补色台位 <input name="slot" type="number" value="1" min="1" max="{slots}"></label>
<label>许可色号 <select name="color">{options}</select></label>
<button type="submit">补色</button></form>
{undo_form}{correction_form}
</div>'''
    content = f'''<section id="draft" data-id="{draft.id}" data-version="{draft.version}" data-release="{draft.release_id}">
<p>工作稿 {draft.id} · 第 {draft.version} 版 · 冻结纹稿 {draft.release_id}{marker}</p>
{table}<p><a href="{base}/proof">查看当前校样</a></p>
{actions}</section>'''
    return render_page("当前工作稿", content, status=status, message=message)


def edit_draft_page(db: Connection, draft_id: int, action: str, fields: dict[str, str]) -> PageResponse:
    correction = read_correction_state(db, draft_id) is not None
    try:
        version = parse_integer_field(fields, "version", "所见稿版")
        if action == "turn":
            first = parse_integer_field(fields, "first", "翻段首格")
            last = parse_integer_field(fields, "last", "翻段末格")
            if correction:
                updated = submit_correction_turn(db, draft_id, version, first, last)
            else:
                updated = submit_turn(db, draft_id, version, first, last)
        elif action == "color":
            slot = parse_integer_field(fields, "slot", "补色台位")
            if correction:
                updated = submit_correction_color(db, draft_id, version, slot, fields.get("color", ""))
            else:
                updated = submit_color(db, draft_id, version, slot, fields.get("color", ""))
        elif action == "undo-turn":
            if not correction:
                raise FormValueError("这不是勘误样带，不能撤销第一翻")
            updated = undo_correction_turn(db, draft_id, version)
        else:
            raise FormValueError("无法办理该工作稿动作")
    except DraftVersionConflict as error:
        return draft_page(db, draft_id, current=error.current, status=409, message=str(error))
    except CorrectionRefused as error:
        return draft_page(db, draft_id, current=error.current, status=409, message=str(error))
    except (FormValueError, InvalidInterval, InvalidSlot, UnknownColor) as error:
        return draft_page(db, draft_id, status=422, message=str(error))
    return draft_page(db, draft_id, current=updated)


def open_correction_page(db: Connection, draft_id: int, fields: dict[str, str]) -> PageResponse:
    try:
        version = parse_integer_field(fields, "version", "所见稿版")
        opened = open_correction(db, draft_id, version)
    except DraftVersionConflict as error:
        return draft_page(db, draft_id, current=error.current, status=409, message="所见的普通稿已过期，请重新开样")
    except CorrectionRefused as error:
        return draft_page(db, draft_id, current=error.current, status=409, message=str(error))
    except FormValueError as error:
        return draft_page(db, draft_id, status=422, message=str(error))
    return draft_page(db, opened.id, current=opened, status=201)
