from contextlib import closing
from dataclasses import dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from web.server import create_server


@dataclass
class Form:
    action: str
    method: str
    fields: dict[str, str]


class Page(HTMLParser):
    def __init__(self, status: int, text: str):
        super().__init__(convert_charrefs=True)
        self.status = status
        self.text = text
        self.sections = {}
        self.forms = {}
        self.rows = []
        self.missing = []
        self._current_form = None
        self._textarea = None
        self._text_parts = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "section" and "data-id" in attributes:
            self.sections[attributes["id"]] = attributes
        if tag == "tr" and "data-slot" in attributes:
            self.rows.append(attributes)
        if tag == "p" and attributes.get("id") == "missing":
            value = attributes["data-slots"]
            self.missing = [int(slot) for slot in value.split(",")] if value else []
        if tag == "form" and "id" in attributes:
            self._current_form = Form(attributes["action"], attributes["method"], {})
            self.forms[attributes["id"]] = self._current_form
        if self._current_form is not None and "name" in attributes:
            if tag == "input":
                self._current_form.fields[attributes["name"]] = attributes.get("value", "")
            if tag == "textarea":
                self._textarea = attributes["name"]
                self._text_parts = []

    def handle_data(self, data):
        if self._textarea is not None:
            self._text_parts.append(data)

    def handle_endtag(self, tag):
        if tag == "textarea" and self._textarea is not None:
            self._current_form.fields[self._textarea] = "".join(self._text_parts).removeprefix("\n")
            self._textarea = None
        if tag == "form":
            self._current_form = None

    def identity(self, section: str) -> int:
        return int(self.sections[section]["data-id"])

    def version(self, section: str) -> int:
        return int(self.sections[section]["data-version"])

    def layout(self) -> list[tuple[int, str, str, str]]:
        return [
            (int(row["data-slot"]), row["data-piece"], row["data-color"], row["data-arrow"])
            for row in self.rows
        ]

    def sources(self) -> list[tuple[str, int, str]]:
        return [
            (row["data-source-mark"], int(row["data-source-line"]), row["data-note"])
            for row in self.rows
        ]

    def references(self) -> dict[int, tuple[int, int]]:
        return {
            int(row["data-slot"]): (int(row["data-approval"]), int(row["data-approval-sheet"]))
            for row in self.rows if row.get("data-approval")
        }


class Window:
    def __init__(self, address: tuple[str, int]):
        self.base = f"http://{address[0]}:{address[1]}"
        self.opener = build_opener(ProxyHandler({}))

    def _read(self, request: Request) -> Page:
        try:
            response = self.opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return Page(response.status, response.read().decode("utf-8"))

    def get(self, path: str) -> Page:
        return self._read(Request(self.base + path))

    def submit(self, form: Form, **fields: object) -> Page:
        values = {**form.fields, **fields}
        query = urlencode(values)
        if form.method.lower() == "get":
            return self.get(f"{form.action}?{query}")
        request = Request(
            self.base + form.action, data=query.encode("ascii"), method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        return self._read(request)


def emit_scenario(*, case_id: str, input: object, expected: object, actual: object,
                  downstream_expected: object, downstream_actual: object,
                  code_paths: list[str], oracle: str) -> None:
    event = dict(case_id=case_id, input=input, expected=expected, actual=actual,
                 downstream_expected=downstream_expected, downstream_actual=downstream_actual,
                 code_paths=code_paths, oracle=oracle)
    print("POINTWISE_SCENARIO " + json.dumps(event, ensure_ascii=False, sort_keys=True), flush=True)


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "workbench.sqlite3"
        self.server = None
        self.addCleanup(self.stop_server)
        self.start_server()
        sample_path = Path(__file__).resolve().parents[1] / "samples" / "four-colors.json"
        self.sample = json.loads(sample_path.read_text(encoding="utf-8"))

    def start_server(self):
        self.server = create_server(self.database, port=0)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()
        self.browser = self.window()

    def stop_server(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join()
            self.server.server_close()
            self.server = None

    def restart(self):
        self.stop_server()
        self.start_server()

    def window(self):
        return Window(self.server.server_address)

    def query(self, sql, parameters=()):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute(sql, parameters).fetchall()

    def counts(self, *tables):
        return tuple(self.query(f"SELECT count(*) FROM {table}")[0][0] for table in tables)

    def load_sample(self, **fields):
        home = self.browser.get("/")
        self.assertEqual(home.status, 200)
        result = self.browser.submit(home.forms["load"], **{**self.sample, **fields})
        self.assertEqual(result.status, 201, result.text)
        return result

    def open_sample(self, release=None):
        if release is None:
            release = self.load_sample()
        draft = self.browser.submit(release.forms["open"])
        self.assertEqual(draft.status, 201, draft.text)
        return draft

    def proof(self, draft):
        page = self.browser.get(f"/drafts/{draft.identity('draft')}/proof")
        self.assertEqual(page.status, 200, page.text)
        return page

    def approve(self, page, *slots):
        for slot in slots:
            page = self.browser.submit(page.forms[f"approve-{slot}"])
            self.assertEqual(page.status, 200, page.text)
        return page

    def sign(self, page):
        result = self.browser.submit(page.forms["sign"])
        self.assertEqual(result.status, 201, result.text)
        return result
