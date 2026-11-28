from tests.http_fixture import WorkbenchTest


class ProofFlowTest(WorkbenchTest):
    def test_current_proof(self):
        draft = self.open_sample()
        proof = self.proof(draft)
        self.assertEqual(proof.layout(), draft.layout())
        self.assertEqual(proof.version("proof"), draft.version("draft"))
        self.assertEqual(proof.missing, [1, 2, 3, 4])
        approved = self.approve(proof, 1, 2)
        self.assertEqual(list(approved.references()), [1, 2])
        self.assertEqual(approved.missing, [3, 4])
        self.assertEqual(self.counts("approvals"), (2,))

    def test_same_sheet(self):
        draft = self.open_sample()
        first = self.proof(draft)
        second_window = self.window()
        path = f"/drafts/{draft.identity('draft')}/proof"
        other = second_window.get(path)
        self.assertEqual(other.status, 200)
        self.assertEqual(other.identity("proof"), first.identity("proof"))
        self.assertEqual(other.layout(), first.layout())
        self.assertEqual(other.references(), first.references())
        approved = self.approve(first, 2)
        reopened = second_window.get(path)
        self.assertEqual(reopened.identity("proof"), first.identity("proof"))
        self.assertEqual(reopened.references(), approved.references())
        self.assertEqual(reopened.missing, [1, 3, 4])
        self.assertEqual(self.counts("proof_sheets", "proof_cells"), (1, 4))

    def test_duplicate_approval(self):
        proof = self.proof(self.open_sample())
        saved = proof.forms["approve-1"]
        first = self.browser.submit(saved)
        self.assertEqual(first.status, 200)
        original = self.query("SELECT id, sheet_id, slot FROM approvals")
        repeated = self.browser.submit(saved)
        self.assertEqual(repeated.status, 200)
        self.assertEqual(self.query("SELECT id, sheet_id, slot FROM approvals"), original)
        self.assertEqual(len(original), 1)
        self.assertEqual(repeated.references(), first.references())
        self.assertEqual(repeated.missing, [2, 3, 4])

    def test_single_cell_full(self):
        release = self.load_sample(rows="A\t白\tR\t起针样\t1\t单格收边")
        proof = self.proof(self.open_sample(release))
        self.assertEqual(proof.missing, [1])
        approved = self.approve(proof, 1)
        self.assertEqual(approved.missing, [])
        self.assertEqual(list(approved.references()), [1])
        self.assertEqual(self.sign(approved).layout(), [(1, "A", "白", "R")])

    def test_stale_proof(self):
        draft = self.open_sample()
        original = self.approve(self.proof(draft), 1)
        other = self.window()
        path = f"/drafts/{draft.identity('draft')}/proof"
        old_page = other.get(path)
        saved = old_page.forms["approve-3"]
        changed = self.browser.submit(draft.forms["color"], slot=3, color="红")
        self.assertEqual(changed.status, 200)
        current = self.proof(changed)
        initial_records = self.query("SELECT id, sheet_id, slot FROM approvals ORDER BY id")
        refused = other.submit(saved)
        self.assertEqual(refused.status, 409)
        self.assertEqual(refused.identity("proof"), current.identity("proof"))
        self.assertNotEqual(refused.identity("proof"), original.identity("proof"))
        self.assertEqual(refused.layout(), changed.layout())
        self.assertEqual(refused.missing, [1, 2, 3, 4])
        self.assertEqual(self.query("SELECT id, sheet_id, slot FROM approvals ORDER BY id"), initial_records)

    def test_unchanged_slot(self):
        draft = self.open_sample()
        proof = self.proof(draft)
        other = self.window()
        path = f"/drafts/{draft.identity('draft')}/proof"
        saved = other.get(path).forms["approve-4"]
        changed = self.browser.submit(draft.forms["color"], slot=3, color="红")
        self.assertEqual(changed.status, 200)
        refused = other.submit(saved)
        self.assertEqual(refused.status, 409)
        self.assertEqual(refused.version("proof"), changed.version("draft"))
        self.assertEqual(refused.sections["proof"]["data-id"], "")
        self.assertEqual(refused.layout()[3], proof.layout()[3])
        self.assertIn(4, refused.missing)
        self.assertEqual(self.counts("proof_sheets", "proof_cells", "approvals"), (1, 4, 0))
        current = self.proof(changed)
        self.assertIn(4, current.missing)
        self.assertEqual(current.references(), {})
        self.assertEqual(self.counts("proof_sheets", "proof_cells", "approvals"), (2, 8, 0))
