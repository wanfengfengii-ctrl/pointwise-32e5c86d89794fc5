from tests.http_fixture import WorkbenchTest, emit_scenario


class DraftFlowTest(WorkbenchTest):
    def assert_unchanged(self, draft, response, status):
        self.assertEqual(response.status, status)
        self.assertEqual(response.identity("draft"), draft.identity("draft"))
        self.assertEqual(response.version("draft"), draft.version("draft"))
        self.assertEqual(response.layout(), draft.layout())
        current = self.browser.get(f"/drafts/{draft.identity('draft')}")
        self.assertEqual(current.version("draft"), draft.version("draft"))
        self.assertEqual(current.layout(), draft.layout())
        self.assertEqual(current.sources(), draft.sources())

    def test_turn_then_color(self):
        draft = self.open_sample()
        flipped = self.browser.submit(draft.forms["turn"], first=1, last=2)
        self.assertEqual(flipped.status, 200)
        self.assertEqual(flipped.version("draft"), draft.version("draft") + 1)
        self.assertEqual(flipped.layout(), [
            (1, "B", "青", "L"), (2, "A", "白", "L"),
            (3, "C", "蓝", "R"), (4, "D", "灰", "R"),
        ])
        self.assertEqual(flipped.sources(), [draft.sources()[i] for i in (1, 0, 2, 3)])
        fresh_view = self.browser.get(f"/drafts/{draft.identity('draft')}")
        self.assertEqual(fresh_view.layout(), flipped.layout())
        colored = self.browser.submit(flipped.forms["color"], slot=1, color="红")
        self.assertEqual(colored.status, 200)
        self.assertEqual(colored.version("draft"), flipped.version("draft") + 1)
        self.assertEqual(colored.layout(), [
            (1, "B", "红", "L"), (2, "A", "白", "L"),
            (3, "C", "蓝", "R"), (4, "D", "灰", "R"),
        ])
        self.assertEqual(colored.sources(), flipped.sources())

    def test_single_slot(self):
        draft = self.open_sample()
        flipped = self.browser.submit(draft.forms["turn"], first=2, last=2)
        self.assertEqual(flipped.status, 200)
        self.assertEqual(flipped.layout(), [
            (1, "A", "白", "R"), (2, "B", "青", "L"),
            (3, "C", "蓝", "R"), (4, "D", "灰", "R"),
        ])
        self.assertEqual(flipped.sources(), draft.sources())
        self.assertEqual(flipped.version("draft"), draft.version("draft") + 1)

    def test_overlapping_turns(self):
        start = self.open_sample()
        first = self.browser.submit(start.forms["turn"], first=1, last=2)
        self.assertEqual(first.status, 200)
        second = self.browser.submit(first.forms["turn"], first=2, last=3)
        self.assertEqual(second.status, 200)
        self.assertEqual(second.version("draft"), start.version("draft") + 2)
        self.assertEqual(second.layout(), [
            (1, "B", "青", "L"), (2, "C", "蓝", "L"),
            (3, "A", "白", "R"), (4, "D", "灰", "R"),
        ])
        colored = self.browser.submit(second.forms["color"], slot=3, color="红")
        expected = [
            (1, "B", "青", "L"), (2, "C", "蓝", "L"),
            (3, "A", "红", "R"), (4, "D", "灰", "R"),
        ]
        self.assertEqual(colored.status, 200)
        self.assertEqual(colored.layout(), expected)
        self.assertEqual(colored.version("draft"), start.version("draft") + 3)
        downstream = self.proof(colored)
        self.assertEqual(downstream.layout(), expected)
        self.assertEqual(downstream.missing, [1, 2, 3, 4])
        emit_scenario(
            case_id="n3.overlapping_turns",
            input={"initial": start.layout(), "turns": [[1, 2], [2, 3]], "color": [3, "红"]},
            expected=expected, actual=colored.layout(),
            downstream_expected={"layout": expected, "missing": [1, 2, 3, 4]},
            downstream_actual={"layout": downstream.layout(), "missing": downstream.missing},
            code_paths=["draft/turns.py", "draft/coloring.py", "draft/revisions.py", "proof/sheets.py"],
            oracle="手算 A 翻转两次仍向右，B 和 C 各翻一次，第 3 格所处实物 A 领红。",
        )

    def test_invalid_interval(self):
        draft = self.open_sample()
        for first, last in ((3, 5), (3, 2), (0, 2)):
            with self.subTest(first=first, last=last):
                response = self.browser.submit(draft.forms["turn"], first=first, last=last)
                self.assert_unchanged(draft, response, 422)

    def test_bad_color(self):
        draft = self.open_sample()
        response = self.browser.submit(draft.forms["color"], slot=2, color="紫")
        self.assert_unchanged(draft, response, 422)

    def test_invalid_color_slot(self):
        draft = self.open_sample()
        response = self.browser.submit(draft.forms["color"], slot=5, color="红")
        self.assert_unchanged(draft, response, 422)

    def test_stale_edit(self):
        draft = self.open_sample()
        second_window = self.window()
        stale = second_window.get(f"/drafts/{draft.identity('draft')}")
        saved_color = stale.forms["color"]
        flipped = self.browser.submit(draft.forms["turn"], first=1, last=2)
        self.assertEqual(flipped.status, 200)
        self.assertEqual(flipped.layout()[0], (1, "B", "青", "L"))
        response = second_window.submit(saved_color, slot=1, color="红")
        self.assert_unchanged(flipped, response, 409)
