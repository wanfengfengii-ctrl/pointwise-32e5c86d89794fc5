from contextlib import closing
import sqlite3

from tests.http_fixture import WorkbenchTest, emit_scenario


class IssueFlowTest(WorkbenchTest):
    def assert_no_ticket(self, response):
        self.assertNotIn("ticket", response.sections)
        self.assertEqual(self.counts("sample_tickets", "sample_cells"), (0, 0))

    def test_incomplete_proof(self):
        proof = self.approve(self.proof(self.open_sample()), 1, 2, 4)
        rejected = self.browser.submit(proof.forms["sign"])
        self.assertEqual(rejected.status, 409)
        self.assertEqual(rejected.identity("proof"), proof.identity("proof"))
        self.assertEqual(rejected.missing, [3])
        self.assertEqual(rejected.references(), proof.references())
        self.assert_no_ticket(rejected)
        ready = self.approve(rejected, 3)
        self.assertEqual(self.sign(ready).references(), ready.references())

    def test_stale_full_sheet(self):
        draft = self.open_sample()
        full = self.approve(self.proof(draft), 1, 2, 3, 4)
        changed = self.browser.submit(draft.forms["turn"], first=1, last=2)
        self.assertEqual(changed.status, 200)
        rejected = self.browser.submit(full.forms["sign"])
        self.assertEqual(rejected.status, 409)
        self.assertEqual(rejected.version("proof"), changed.version("draft"))
        self.assertEqual(rejected.layout(), changed.layout())
        self.assertEqual(rejected.missing, [1, 2, 3, 4])
        self.assertEqual(self.counts("proof_sheets", "approvals"), (1, 4))
        self.assert_no_ticket(rejected)

    def test_foreign_sheet(self):
        release = self.load_sample()
        target = self.proof(self.open_sample(release))
        foreign = self.approve(self.proof(self.open_sample(release)), 1, 2, 3, 4)
        self.assertEqual(foreign.version("proof"), target.version("proof"))
        rejected = self.browser.submit(target.forms["sign"], sheet_id=foreign.identity("proof"))
        self.assertEqual(rejected.status, 409)
        self.assertEqual(rejected.identity("proof"), target.identity("proof"))
        self.assertEqual(rejected.references(), {})
        self.assertEqual(rejected.missing, [1, 2, 3, 4])
        self.assert_no_ticket(rejected)

    def test_original_ticket_after_restart(self):
        release = self.load_sample()
        draft = self.open_sample(release)
        flipped = self.browser.submit(draft.forms["turn"], first=1, last=2)
        self.assertEqual(flipped.status, 200)
        colored = self.browser.submit(flipped.forms["color"], slot=1, color="红")
        self.assertEqual(colored.status, 200)
        proof = self.approve(self.proof(colored), 1, 2, 3, 4)
        self.assertEqual(proof.missing, [])
        self.assertEqual(list(proof.references()), [1, 2, 3, 4])
        sheet_id = proof.identity("proof")
        refs = proof.references()
        self.assertEqual({reference[1] for reference in refs.values()}, {sheet_id})
        signed = self.sign(proof)
        ticket_id = signed.identity("ticket")
        other = self.open_sample(release)
        self.assertNotEqual(other.identity("draft"), draft.identity("draft"))
        changed = self.browser.submit(other.forms["color"], slot=4, color="红")
        self.assertEqual(changed.status, 200)
        self.assertEqual(changed.layout()[3], (4, "D", "红", "R"))
        self.restart()
        lookup = self.browser.get("/tickets")
        self.assertEqual(lookup.status, 200)
        reloaded = self.browser.submit(lookup.forms["lookup"], ticket_id=ticket_id)
        self.assertEqual(reloaded.status, 200)
        self.assertEqual(reloaded.identity("ticket"), ticket_id)
        self.assertEqual(reloaded.sections["ticket"], signed.sections["ticket"])
        self.assertEqual(int(reloaded.sections["ticket"]["data-release"]), release.identity("release"))
        self.assertEqual(int(reloaded.sections["ticket"]["data-draft"]), draft.identity("draft"))
        self.assertEqual(int(reloaded.sections["ticket"]["data-sheet"]), sheet_id)
        self.assertEqual(reloaded.version("ticket"), colored.version("draft"))
        expected_layout = [
            (1, "B", "红", "L"), (2, "A", "白", "L"),
            (3, "C", "蓝", "R"), (4, "D", "灰", "R"),
        ]
        expected_sources = [
            ("斜纹练习", 11, "回针压边"), ("平纹练习", 14, "起针留边"),
            ("平纹练习", 13, "挑二压一"), ("斜纹练习", 12, "收边打结"),
        ]
        self.assertEqual(colored.layout(), expected_layout)
        self.assertEqual(signed.layout(), expected_layout)
        self.assertEqual(reloaded.layout(), expected_layout)
        self.assertEqual(signed.sources(), expected_sources)
        self.assertEqual(reloaded.sources(), expected_sources)
        self.assertEqual(signed.references(), refs)
        self.assertEqual(reloaded.references(), refs)
        self.assertEqual(self.counts("sample_tickets", "sample_cells"), (1, 4))
        emit_scenario(
            case_id="n8",
            input={"pattern": self.sample, "turn": [1, 2], "color": [1, "红"],
                   "other_draft_color": [4, "红"], "ticket_id": ticket_id,
                   "approval_references": refs},
            expected=expected_layout, actual=colored.layout(),
            downstream_expected={"layout": expected_layout, "sources": expected_sources, "approvals": refs},
            downstream_actual={"layout": reloaded.layout(), "sources": reloaded.sources(),
                               "approvals": reloaded.references()},
            code_paths=["pattern/imports.py", "draft/turns.py", "draft/coloring.py", "proof/eligibility.py",
                        "issue/provenance.py", "issue/register.py", "issue/records.py", "issue/lookup.py"],
            oracle="手算翻段与补色。原稿行和批注按当前布片原号查示例输入，核准号按同格实办回执对照。",
        )

    def test_turned_source(self):
        draft = self.open_sample()
        turned = self.browser.submit(draft.forms["turn"], first=1, last=2)
        self.assertEqual(turned.status, 200)
        proof = self.approve(self.proof(turned), 2, 1, 4, 3)
        signed = self.sign(proof)
        looked_up = self.browser.get(f"/tickets/{signed.identity('ticket')}")
        self.assertEqual(looked_up.status, 200)
        self.assertEqual(looked_up.layout()[:2], [(1, "B", "青", "L"), (2, "A", "白", "L")])
        self.assertEqual(looked_up.sources()[:2], [
            ("斜纹练习", 11, "回针压边"), ("平纹练习", 14, "起针留边"),
        ])
        self.assertEqual(looked_up.references()[1], proof.references()[1])
        self.assertEqual(looked_up.references()[2], proof.references()[2])

    def test_same_draft_edit(self):
        draft = self.open_sample()
        flipped = self.browser.submit(draft.forms["turn"], first=2, last=4)
        self.assertEqual(flipped.status, 200)
        full = self.approve(self.proof(flipped), 1, 2, 3, 4)
        signed = self.sign(full)
        changed = self.browser.submit(flipped.forms["color"], slot=2, color="红")
        self.assertEqual(changed.status, 200)
        self.assertEqual(changed.layout()[1], (2, "D", "红", "L"))
        self.assertEqual(signed.layout()[1], (2, "D", "灰", "L"))
        self.restart()
        original = self.browser.get(f"/tickets/{signed.identity('ticket')}")
        self.assertEqual(original.status, 200)
        self.assertEqual(original.sections["ticket"], signed.sections["ticket"])
        self.assertEqual(original.layout(), signed.layout())
        self.assertEqual(original.sources(), signed.sources())
        self.assertEqual(original.references(), signed.references())
        current = self.browser.get(f"/drafts/{draft.identity('draft')}")
        self.assertEqual(current.version("draft"), changed.version("draft"))
        self.assertEqual(current.layout(), changed.layout())

    def test_unknown_ticket(self):
        page = self.browser.get("/tickets/100000")
        self.assertEqual(page.status, 404)
        self.assert_no_ticket(page)

    def test_failed_ticket_write_rolls_back(self):
        proof = self.approve(self.proof(self.open_sample()), 1, 2, 3, 4)
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("""
                CREATE TRIGGER reject_second_sample_cell
                BEFORE INSERT ON sample_cells WHEN NEW.slot = 2
                BEGIN SELECT RAISE(ABORT, 'sample cell cannot be recorded'); END
            """)
            db.commit()
        failure = self.browser.submit(proof.forms["sign"])
        self.assertEqual(failure.status, 500)
        self.assert_no_ticket(failure)
        self.assertEqual(self.counts("approvals"), (4,))
