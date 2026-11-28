from sqlite3 import Connection

from draft.layouts import InvalidSlot
from proof.approvals import StaleProof, approve_slot, list_approvals
from proof.coverage import summarize_coverage
from proof.sheets import ProofSheet, get_or_create_current_sheet, project_current_sheet
from web.forms import (FormValueError, PageResponse, hidden_fields,
                       parse_integer_field, render_page, strip_row, strip_table)


def render_proof(db: Connection, sheet: ProofSheet, *, status: int = 200, message: str = "") -> PageResponse:
    coverage = summarize_coverage(sheet, list_approvals(db, sheet.id))
    by_slot = {record.slot: record for record in coverage.approved}
    base = f"/drafts/{sheet.draft_id}"
    rows = []
    for cell in sheet.cells:
        approval = by_slot.get(cell.slot)
        if approval is not None:
            result = f"已核准 #{approval.id}"
        elif sheet.id is not None:
            fields = hidden_fields(sheet_id=sheet.id, slot=cell.slot)
            result = f'''<form id="approve-{cell.slot}" method="post" action="{base}/approve">
{fields}<button type="submit">核准第 {cell.slot} 格</button></form>'''
        else:
            result = "待核准"
        rows.append(strip_row(
            cell, tail=f"<td>{result}</td>",
            approval=approval.id if approval else "",
            approval_sheet=approval.sheet_id if approval else "",
        ))
    if sheet.id is None:
        registered_id = ""
        header = "当前版尚未登记校样"
        sign = f'<a href="{base}/proof">打开当前版校样</a>'
    else:
        registered_id = str(sheet.id)
        header = f"校样号 {sheet.id}"
        fields = hidden_fields(sheet_id=sheet.id)
        sign = f'''<form id="sign" method="post" action="{base}/sign">
{fields}<button type="submit">签出领样</button></form>'''
    missing_text = "、".join(map(str, coverage.missing))
    missing_data = ",".join(map(str, coverage.missing))
    content = f'''<section id="proof" data-id="{registered_id}" data-draft="{sheet.draft_id}" data-version="{sheet.version}">
<p>工作稿 {sheet.draft_id} · 第 {sheet.version} 版 · {header}</p>
<p><a href="{base}">回到工作稿</a></p>{strip_table(rows, '核准')}
<p id="missing" data-slots="{missing_data}">{'欠核台位 ' + missing_text if missing_text else '全格已核准'}</p>
{sign}</section>'''
    return render_page("工作稿校样", content, status=status, message=message)


def proof_page(db: Connection, draft_id: int) -> PageResponse:
    return render_proof(db, get_or_create_current_sheet(db, draft_id))


def approve_page(db: Connection, draft_id: int, fields: dict[str, str]) -> PageResponse:
    try:
        sheet_id = parse_integer_field(fields, "sheet_id", "所见校样号")
        slot = parse_integer_field(fields, "slot", "核准台位")
        approval = approve_slot(db, draft_id, sheet_id, slot)
    except StaleProof as error:
        return render_proof(db, error.current, status=409, message=str(error))
    except (FormValueError, InvalidSlot) as error:
        return render_proof(db, project_current_sheet(db, draft_id), status=422, message=str(error))
    return render_proof(db, project_current_sheet(db, draft_id), message=f"已核准第 {approval.slot} 格")
