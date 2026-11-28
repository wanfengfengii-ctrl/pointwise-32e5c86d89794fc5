import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from os import PathLike
import re
import sqlite3
from urllib.parse import urlsplit

from draft.layouts import DraftNotFound
from web.draft import draft_page, edit_draft_page, open_correction_page
from web.forms import FormValueError, PageResponse, parse_form, parse_integer_field, render_page
from web.intake import intake_page, load_pattern_page, open_strip_page
from web.issue import sign_page, ticket_page
from web.proof import approve_page, proof_page
from web.storage import initialize_database, request_transaction


_DRAFT_PATH = re.compile(r"/drafts/([^/]+)(?:/(proof|turn|color|undo-turn|correction|approve|sign))?")
_TICKET_PATH = re.compile(r"/tickets/([^/]+)")
_MAX_FORM = 256 * 1024


def _dispatch(db: sqlite3.Connection, method: str, path: str,
              fields: dict[str, str], draft_route: re.Match[str] | None) -> PageResponse:
    if method == "GET":
        if path == "/":
            return intake_page()
        if path == "/tickets":
            if "ticket_id" not in fields:
                return ticket_page(db)
            return ticket_page(db, parse_integer_field(fields, "ticket_id", "领样号"))
        ticket_route = _TICKET_PATH.fullmatch(path)
        if ticket_route:
            values = {"ticket_id": ticket_route[1]}
            return ticket_page(db, parse_integer_field(values, "ticket_id", "领样号"))
    if method == "POST":
        if path == "/patterns":
            return load_pattern_page(db, fields)
        if path == "/drafts":
            return open_strip_page(db, fields)
    if draft_route:
        draft_id = parse_integer_field({"id": draft_route[1]}, "id", "工作稿号")
        action = draft_route[2]
        if method == "GET":
            if action is None:
                return draft_page(db, draft_id)
            if action == "proof":
                return proof_page(db, draft_id)
        if method == "POST":
            if action in ("turn", "color", "undo-turn"):
                return edit_draft_page(db, draft_id, action, fields)
            if action == "correction":
                return open_correction_page(db, draft_id, fields)
            if action == "approve":
                return approve_page(db, draft_id, fields)
            if action == "sign":
                return sign_page(db, draft_id, fields)
    return render_page("找不到页面", "", status=404)


class WorkbenchHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def _read_form(self) -> dict[str, str]:
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            raise FormValueError("请以网页表单提交")
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError as error:
            raise FormValueError("缺少有效的表单长度") from error
        if not 0 <= size <= _MAX_FORM:
            raise FormValueError("表单长度超出范围")
        body = self.rfile.read(size)
        if len(body) != size:
            raise FormValueError("表单内容没有收齐")
        return parse_form(body)

    def _handle(self, method: str) -> None:
        try:
            target = urlsplit(self.path)
            fields = self._read_form() if method == "POST" else parse_form(target.query.encode("utf-8"))
            draft_route = _DRAFT_PATH.fullmatch(target.path)
            write = method == "POST" or (draft_route is not None and draft_route[2] == "proof")
            with request_transaction(self.server.db_path, write=write) as db:
                response = _dispatch(db, method, target.path, fields, draft_route)
        except (FormValueError, DraftNotFound) as error:
            status = 422 if isinstance(error, FormValueError) else 404
            response = render_page("未能办理", "", status=status, message=str(error))
        except sqlite3.Error as error:
            self.log_error("SQLite %s", error)
            response = render_page("未能办理", "", status=500, message="数据库未能完成本次请求")
        payload = response.html.encode("utf-8")
        self.send_response(response.status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)


class WorkbenchServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], db_path: str | PathLike[str]):
        self.db_path = db_path
        super().__init__(address, WorkbenchHandler)


def create_server(db_path: str | PathLike[str], host: str = "127.0.0.1", port: int = 8000) -> WorkbenchServer:
    initialize_database(db_path)
    return WorkbenchServer((host, port), db_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="青槐织带校样台")
    parser.add_argument("--db", default="classroom.sqlite3", help="SQLite 数据库路径")
    parser.add_argument("--port", type=int, default=8000, help="本地 HTTP 端口")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口须在 0 至 65535 之间")
    with create_server(args.db, port=args.port) as server:
        print(f"青槐织带校样台 http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
