from sqlite3 import Connection

from issue.lookup import TicketNotFound, read_signed_sample
from issue.register import sign_sample
from issue.snapshots import SignedSample
from proof.eligibility import SignConflict
from web.forms import (SOURCE_HEADINGS, PageResponse, parse_integer_field,
                       render_page, strip_row, strip_table)
from web.proof import render_proof


def _lookup_form(ticket_id: int | None = None) -> str:
    value = "" if ticket_id is None else str(ticket_id)
    return f'''<form id="lookup" method="get" action="/tickets">
<label>领样号 <input name="ticket_id" inputmode="numeric" value="{value}"></label>
<button type="submit">查询原单</button></form>'''


def _show_sample(sample: SignedSample, *, status: int = 200) -> PageResponse:
    rows = []
    for cell in sample.cells:
        source = cell.provenance
        approval = f"核准 #{source.approval_id} · 校样 {source.approval_sheet_id}"
        rows.append(strip_row(
            cell, source=source, tail=f"<td>{approval}</td>",
            approval=source.approval_id, approval_sheet=source.approval_sheet_id,
        ))
    content = f'''<section id="ticket" data-id="{sample.id}" data-release="{sample.release_id}"
 data-draft="{sample.draft_id}" data-version="{sample.version}" data-sheet="{sample.sheet_id}">
<p>领样号 {sample.id} · 冻结纹稿 {sample.release_id} · 工作稿 {sample.draft_id} 第 {sample.version} 版 · 校样 {sample.sheet_id}</p>
{strip_table(rows, *SOURCE_HEADINGS, '核准出处')}
<p><a href="/tickets/{sample.id}">按原号查阅</a> · <a href="/drafts/{sample.draft_id}">打开工作稿</a></p>
</section>'''
    return render_page("固定领样单", content, status=status)


def sign_page(db: Connection, draft_id: int, fields: dict[str, str]) -> PageResponse:
    sheet_id = parse_integer_field(fields, "sheet_id", "所见校样号")
    try:
        sample = sign_sample(db, draft_id, sheet_id)
    except SignConflict as error:
        return render_proof(db, error.current, status=409, message=str(error))
    return _show_sample(sample, status=201)


def ticket_page(db: Connection, ticket_id: int | None = None) -> PageResponse:
    if ticket_id is None:
        return render_page("按号领样", _lookup_form())
    try:
        sample = read_signed_sample(db, ticket_id)
    except TicketNotFound as error:
        return render_page("按号领样", _lookup_form(ticket_id), status=404, message=str(error))
    return _show_sample(sample)
