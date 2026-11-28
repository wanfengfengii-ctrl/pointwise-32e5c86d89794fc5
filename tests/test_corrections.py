from tests.http_fixture import Form, WorkbenchTest, emit_scenario


class CorrectionFlowTest(WorkbenchTest):
    def open_correction(self, draft):
        """从普通稿的当前页另开一条勘误样带。"""
        page = self.browser.submit(draft.forms["correction"])
        self.assertEqual(page.status, 201, page.text)
        self.assertNotEqual(page.identity("draft"), draft.identity("draft"))
        return page

    def test_open_correction_from_current_draft(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        self.assertEqual(corrected.version("draft"), 1)
        self.assertEqual(corrected.layout(), draft.layout())
        self.assertEqual(corrected.sources(), draft.sources())
        self.assertEqual(int(corrected.sections["draft"]["data-release"]),
                         int(draft.sections["draft"]["data-release"]))
        # 来源普通稿不受影响，仍可照常编辑。
        changed = self.browser.submit(draft.forms["color"], slot=1, color="红")
        self.assertEqual(changed.status, 200)
        untouched = self.browser.get(f"/drafts/{corrected.identity('draft')}")
        self.assertEqual(untouched.layout(), corrected.layout())

    def test_open_correction_from_stale_draft_form(self):
        draft = self.open_sample()
        other = self.window()
        stale = other.get(f"/drafts/{draft.identity('draft')}")
        changed = self.browser.submit(draft.forms["color"], slot=1, color="红")
        self.assertEqual(changed.status, 200)
        refused = other.submit(stale.forms["correction"])
        self.assertEqual(refused.status, 409)
        self.assertEqual(refused.identity("draft"), draft.identity("draft"))
        self.assertEqual(refused.version("draft"), changed.version("draft"))
        self.assertEqual(refused.layout(), changed.layout())
        self.assertEqual(self.counts("correction_strips"), (0,))

    def test_two_turns_then_undo(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        first = self.browser.submit(corrected.forms["turn"], first=1, last=2)
        self.assertEqual(first.status, 200)
        self.assertEqual(first.layout(), [
            (1, "B", "青", "L"), (2, "A", "白", "L"),
            (3, "C", "蓝", "R"), (4, "D", "灰", "R"),
        ])
        second = self.browser.submit(first.forms["turn"], first=2, last=3)
        self.assertEqual(second.status, 200)
        self.assertEqual(second.layout(), [
            (1, "B", "青", "L"), (2, "C", "蓝", "L"),
            (3, "A", "白", "R"), (4, "D", "灰", "R"),
        ])
        colored = self.browser.submit(second.forms["color"], slot=3, color="红")
        self.assertEqual(colored.status, 200)
        self.assertEqual(colored.layout()[2], (3, "A", "红", "R"))
        undone = self.browser.submit(colored.forms["undo-turn"])
        self.assertEqual(undone.status, 200)
        self.assertEqual(undone.layout(), [
            (1, "A", "红", "R"), (2, "C", "蓝", "L"),
            (3, "B", "青", "L"), (4, "D", "灰", "R"),
        ])
        # 已有第二次翻段和补色事件按下一次实际办理保留。
        self.assertEqual(int(undone.sections["draft"]["data-version"]), colored.version("draft") + 1)

    def test_undo_rules(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        # 未做两次翻段就撤销。
        early = self.browser.submit(corrected.forms["undo-turn"])
        self.assertEqual(early.status, 409)
        self.assertEqual(early.version("draft"), 1)
        first = self.browser.submit(corrected.forms["turn"], first=1, last=2)
        second = self.browser.submit(first.forms["turn"], first=2, last=3)
        self.assertEqual(second.status, 200)
        # 第三次翻段被拒。
        third = self.browser.submit(second.forms["turn"], first=1, last=1)
        self.assertEqual(third.status, 409)
        self.assertEqual(third.version("draft"), second.version("draft"))
        done = self.browser.submit(second.forms["undo-turn"])
        self.assertEqual(done.status, 200)
        # 已撤销后再撤。
        twice = self.browser.submit(done.forms["undo-turn"])
        self.assertEqual(twice.status, 409)
        self.assertEqual(twice.version("draft"), done.version("draft"))
        self.assertEqual(twice.layout(), done.layout())
        # 撤销不恢复翻段次数，不能再翻。
        again = self.browser.submit(done.forms["turn"], first=1, last=1)
        self.assertEqual(again.status, 409)
        self.assertEqual(again.version("draft"), done.version("draft"))

    def test_stale_undo_form(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        first = self.browser.submit(corrected.forms["turn"], first=1, last=2)
        second = self.browser.submit(first.forms["turn"], first=2, last=3)
        other = self.window()
        stale = other.get(f"/drafts/{corrected.identity('draft')}")
        saved_undo = stale.forms["undo-turn"]
        colored = self.browser.submit(second.forms["color"], slot=3, color="红")
        self.assertEqual(colored.status, 200)
        refused = other.submit(saved_undo)
        self.assertEqual(refused.status, 409)
        self.assertEqual(refused.version("draft"), colored.version("draft"))
        self.assertEqual(refused.layout(), colored.layout())
        # 拒办不增加稿版。
        self.assertEqual(int(refused.sections["draft"]["data-version"]), colored.version("draft"))

    def test_no_correction_from_correction(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        self.assertNotIn("correction", corrected.forms)
        refused = self.browser.submit(
            Form(f"/drafts/{corrected.identity('draft')}/correction", "post",
                 {"version": str(corrected.version("draft"))}))
        self.assertEqual(refused.status, 409)
        self.assertEqual(self.counts("correction_strips"), (1,))

    def test_correction_approval_and_sign(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        first = self.browser.submit(corrected.forms["turn"], first=1, last=2)
        second = self.browser.submit(first.forms["turn"], first=2, last=3)
        colored = self.browser.submit(second.forms["color"], slot=3, color="红")
        # 另一窗口保留第 2 格（C 蓝 ←）的旧校样表单。
        other = self.window()
        path = f"/drafts/{corrected.identity('draft')}/proof"
        old_page = other.get(path)
        saved_slot2 = old_page.forms["approve-2"]
        old_sheet = old_page.identity("proof")
        # 补红后的当前校样另存第 3、4 格表单。
        colored_proof = self.proof(colored)
        saved_slot3 = colored_proof.forms["approve-3"]
        saved_slot4 = colored_proof.forms["approve-4"]
        # 用旧版所见的第 2 格表单办理，核准出处应是旧校样。
        approved2 = other.submit(saved_slot2)
        self.assertEqual(approved2.status, 200, approved2.text)
        self.assertEqual(approved2.references()[2][1], old_sheet)
        self.approve(colored_proof, 1)
        three = self.browser.submit(saved_slot3)
        self.assertEqual(three.status, 200, three.text)
        four = self.browser.submit(saved_slot4)
        self.assertEqual(four.status, 200, four.text)
        self.assertEqual(four.missing, [])
        self.assertEqual(four.references()[2][1], old_sheet)
        pre_sign = self.browser.get(f"/drafts/{corrected.identity('draft')}")
        signed = self.sign(four)
        ticket_id = signed.identity("ticket")
        ticket = self.browser.get(f"/tickets/{ticket_id}")
        self.assertEqual(ticket.status, 200)
        self.assertEqual(ticket.layout(), signed.layout())
        self.assertEqual(ticket.references(), signed.references())
        self.assertEqual([row[1] for row in ticket.layout()][:4], ["B", "C", "A", "D"])
        # 签出后封稿：编辑和核准都返回 409。
        sealed_edit = self.browser.submit(pre_sign.forms["turn"], first=1, last=1)
        self.assertEqual(sealed_edit.status, 409)
        sealed_proof = self.proof(corrected)
        self.assertEqual(sealed_proof.missing, [])
        self.assertNotIn("sign", sealed_proof.forms)
        for form_id in ("approve-1", "approve-2", "approve-3", "approve-4"):
            self.assertNotIn(form_id, sealed_proof.forms)
        # 直接 POST 旧核准或撤销表单也返回 409。
        sealed_approve = self.browser.submit(
            Form(f"/drafts/{corrected.identity('draft')}/approve", "post",
                 {"sheet_id": str(sealed_proof.identity("proof")), "slot": "1"}))
        self.assertEqual(sealed_approve.status, 409)
        sealed_undo = self.browser.submit(
            Form(f"/drafts/{corrected.identity('draft')}/undo-turn", "post",
                 {"version": str(sealed_proof.version("proof"))}))
        self.assertEqual(sealed_undo.status, 409)

    def test_content_recurrence_does_not_restore(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        # 单翻第 1 格得 A←，留该格表单并核准。
        first = self.browser.submit(corrected.forms["turn"], first=1, last=1)
        self.assertEqual(first.layout()[0], (1, "A", "白", "L"))
        page = self.proof(first)
        saved = page.forms["approve-1"]
        approved = self.browser.submit(saved)
        self.assertEqual(approved.status, 200)
        refs_before = approved.references()
        # 第二翻仍单翻第 1 格得 A→，失去旧核准。
        second = self.browser.submit(first.forms["turn"], first=1, last=1)
        self.assertEqual(second.layout()[0], (1, "A", "白", "R"))
        lost = self.proof(second)
        self.assertIn(1, lost.missing)
        self.assertEqual(lost.references(), {})
        # 撤销第一翻后 A← 复现，但仍欠核。
        undone = self.browser.submit(second.forms["undo-turn"])
        self.assertEqual(undone.status, 200)
        self.assertEqual(undone.layout()[0], (1, "A", "白", "L"))
        after = self.proof(undone)
        self.assertIn(1, after.missing)
        self.assertEqual(after.references(), {})
        # 显式提交先前所留的 A← 表单可以重新办理。
        resubmitted = self.browser.submit(saved)
        self.assertEqual(resubmitted.status, 200)
        self.assertEqual(resubmitted.references()[1], refs_before[1])

    def test_wrong_slot_old_form_and_foreign_sheet(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        first = self.browser.submit(corrected.forms["turn"], first=1, last=2)
        second = self.browser.submit(first.forms["turn"], first=2, last=3)
        colored = self.browser.submit(second.forms["color"], slot=3, color="红")
        page = self.proof(colored)
        saved3 = page.forms["approve-3"]
        undone = self.browser.submit(colored.forms["undo-turn"])
        self.assertEqual(undone.status, 200)
        # 撤销后第 3 格变为 B，旧第 3 格表单（A 红 →）不符。
        stale = self.browser.submit(saved3)
        self.assertEqual(stale.status, 409)
        self.assertEqual(stale.layout()[2][1], "B")
        self.assertEqual(stale.version("proof"), undone.version("draft"))
        # 另一条普通稿的校样不能核准勘误样带。
        foreign_page = self.proof(self.open_sample())
        foreign_sheet = foreign_page.identity("proof")
        refused = self.browser.submit(
            Form(f"/drafts/{corrected.identity('draft')}/approve", "post",
                 {"sheet_id": str(foreign_sheet), "slot": "1"}))
        self.assertEqual(refused.status, 409)
        self.assertEqual(refused.version("proof"), undone.version("draft"))
        self.assertEqual(refused.layout(), undone.layout())

    def test_four_piece_full_scenario(self):
        draft = self.open_sample()
        corrected = self.open_correction(draft)
        first = self.browser.submit(corrected.forms["turn"], first=1, last=2)
        second = self.browser.submit(first.forms["turn"], first=2, last=3)
        # 留第 2 格旧表单。
        other = self.window()
        path = f"/drafts/{corrected.identity('draft')}/proof"
        old_page = other.get(path)
        saved_slot2 = old_page.forms["approve-2"]
        old_sheet = old_page.identity("proof")
        colored = self.browser.submit(second.forms["color"], slot=3, color="红")
        after_color = self.proof(colored)
        saved_slot3 = after_color.forms["approve-3"]
        saved_slot4 = after_color.forms["approve-4"]
        # 审定 1、2、3；第 2 格用旧表单。
        one = self.browser.submit(after_color.forms["approve-1"])
        self.assertEqual(one.status, 200)
        two = other.submit(saved_slot2)
        self.assertEqual(two.status, 200)
        three = self.browser.submit(saved_slot3)
        self.assertEqual(three.status, 200)
        self.assertEqual(three.missing, [4])
        self.assertEqual(three.references()[2][1], old_sheet)
        # 撤销第一翻（撤销表单在工作稿页）。
        draft_view = self.browser.get(f"/drafts/{corrected.identity('draft')}")
        undone = self.browser.submit(draft_view.forms["undo-turn"])
        self.assertEqual(undone.status, 200)
        self.assertEqual(undone.layout(), [
            (1, "A", "红", "R"), (2, "C", "蓝", "L"),
            (3, "B", "青", "L"), (4, "D", "灰", "R"),
        ])
        # 第 2 格原核准保留；第 1、3 格失效。
        current = self.proof(undone)
        self.assertEqual(current.missing, [1, 3, 4])
        self.assertEqual(current.references()[2], three.references()[2])
        # 旧第 3 格表单不符，第 4 格旧表单可核准。
        stale3 = self.browser.submit(saved_slot3)
        self.assertEqual(stale3.status, 409)
        ok4 = self.browser.submit(saved_slot4)
        self.assertEqual(ok4.status, 200)
        # 仍欠第 1、3 格，不能签出。
        rejected = self.browser.submit(ok4.forms["sign"])
        self.assertEqual(rejected.status, 409)
        self.assertEqual(rejected.missing, [1, 3])
        # 重核两格后签出。
        ready = self.approve(rejected, 1, 3)
        signed = self.sign(ready)
        self.assertEqual([row[1] for row in signed.sources()], [14, 13, 11, 12])
        self.assertEqual([source[0] for source in signed.sources()],
                         ["平纹练习", "平纹练习", "斜纹练习", "斜纹练习"])
        refs = signed.references()
        self.assertEqual(refs[2][1], old_sheet)
        self.assertEqual(refs[4][1], after_color.identity("proof"))
        # 撤销表单再次提交返回 409，保留首次结果。
        again = self.browser.submit(undone.forms["undo-turn"])
        self.assertEqual(again.status, 409)
        self.assertEqual(again.layout(), undone.layout())
        # 重开后按原号查回。
        self.restart()
        lookup = self.browser.get(f"/tickets/{signed.identity('ticket')}")
        self.assertEqual(lookup.status, 200)
        self.assertEqual(lookup.layout(), signed.layout())
        self.assertEqual(lookup.sources(), signed.sources())
        self.assertEqual(lookup.references(), signed.references())
        self.assertEqual(self.counts("sample_tickets", "sample_cells"), (1, 4))
        emit_scenario(
            case_id="correction.four-pieces",
            input={"pattern": self.sample, "turns": [[1, 2], [2, 3]], "color": [3, "红"]},
            expected=[
                (1, "A", "红", "R"), (2, "C", "蓝", "L"),
                (3, "B", "青", "L"), (4, "D", "灰", "R"),
            ],
            actual=undone.layout(),
            downstream_expected={
                "layout": [
                    (1, "A", "红", "R"), (2, "C", "蓝", "L"),
                    (3, "B", "青", "L"), (4, "D", "灰", "R"),
                ],
                "sources": [14, 13, 11, 12],
                "old_slot2_form": "200（保留原核准与旧校样出处）",
                "stale_slot3_form": 409,
                "slot4_old_form": 200,
                "sign_after_undo_missing": [1, 3],
                "ticket_id": signed.identity("ticket"),
            },
            downstream_actual={
                "layout": lookup.layout(),
                "sources": [source[1] for source in lookup.sources()],
                "references": lookup.references(),
            },
            code_paths=["draft/correction.py", "proof/correction_approvals.py",
                        "proof/eligibility.py", "issue/register.py", "issue/records.py", "issue/lookup.py"],
            oracle="手算两次翻段、第 3 格补红（A 领红）后撤销第一翻；原稿行按布片原号查回，"
                   "核准出处旧页 2 格保留、补红后第 4 格保留。",
        )

