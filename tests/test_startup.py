from tests.http_fixture import WorkbenchTest
from web.storage import initialize_database


class StartupFlowTest(WorkbenchTest):
    def test_reinitialize(self):
        self.assertEqual(self.counts("pattern_releases", "working_strips", "sample_tickets"), (0, 0, 0))
        draft = self.open_sample()
        changed = self.browser.submit(draft.forms["color"], slot=4, color="红")
        self.assertEqual(changed.status, 200)
        self.assertEqual(changed.layout()[3], (4, "D", "红", "R"))
        proof = self.approve(self.proof(changed), 1, 2, 3, 4)
        signed = self.sign(proof)
        tables = ("pattern_releases", "release_colors", "initial_cells", "working_strips", "working_cells",
                  "proof_sheets", "proof_cells", "approvals", "sample_tickets", "sample_cells")
        expected_counts = (1, 5, 4, 1, 4, 1, 4, 4, 1, 4)
        self.assertEqual(self.counts(*tables), expected_counts)
        self.stop_server()
        initialize_database(self.database)
        initialize_database(self.database)
        self.start_server()
        current = self.browser.get(f"/drafts/{draft.identity('draft')}")
        self.assertEqual(current.status, 200)
        self.assertEqual(current.version("draft"), changed.version("draft"))
        self.assertEqual(current.layout(), changed.layout())
        self.assertEqual(current.sources(), changed.sources())
        reopened = self.proof(current)
        self.assertEqual(reopened.identity("proof"), proof.identity("proof"))
        self.assertEqual(reopened.references(), proof.references())
        self.assertEqual(reopened.missing, [])
        ticket = self.browser.get(f"/tickets/{signed.identity('ticket')}")
        self.assertEqual(ticket.status, 200)
        self.assertEqual(ticket.sections["ticket"], signed.sections["ticket"])
        self.assertEqual(ticket.layout(), signed.layout())
        self.assertEqual(ticket.sources(), signed.sources())
        self.assertEqual(ticket.references(), signed.references())
        self.assertEqual(self.counts(*tables), expected_counts)
