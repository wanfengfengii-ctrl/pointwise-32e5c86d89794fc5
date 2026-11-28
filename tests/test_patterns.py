from tests.http_fixture import WorkbenchTest


class PatternFlowTest(WorkbenchTest):
    def test_open_from_release(self):
        expected_layout = [
            (1, "A", "白", "R"), (2, "B", "青", "R"),
            (3, "C", "蓝", "R"), (4, "D", "灰", "R"),
        ]
        expected_sources = [
            ("平纹练习", 14, "起针留边"), ("斜纹练习", 11, "回针压边"),
            ("平纹练习", 13, "挑二压一"), ("斜纹练习", 12, "收边打结"),
        ]
        release = self.load_sample()
        self.assertEqual(release.layout(), expected_layout)
        self.assertEqual(release.sources(), expected_sources)
        draft = self.open_sample(release)
        self.assertEqual(draft.version("draft"), 1)
        self.assertEqual(draft.layout(), expected_layout)
        self.assertEqual(draft.sources(), expected_sources)
        self.assertEqual(int(draft.sections["draft"]["data-release"]), release.identity("release"))

    def test_invalid_release(self):
        rows = self.sample["rows"]
        invalid = {
            "duplicate_piece": rows.replace("B\t", "A\t", 1),
            "unknown_color": rows.replace("\t白\t", "\t<紫&>\t", 1),
            "empty_pattern": "\n\n",
            "bad_arrow": rows.replace("\tR\t", "\t上\t", 1),
        }
        home = self.browser.get("/")
        for case, value in invalid.items():
            with self.subTest(case=case):
                failure = self.browser.submit(home.forms["load"], palette=self.sample["palette"], rows=value)
                self.assertEqual(failure.status, 422)
                self.assertEqual(failure.forms["load"].fields["palette"], self.sample["palette"])
                self.assertEqual(failure.forms["load"].fields["rows"], value)
                self.assertNotIn("release", failure.sections)
                self.assertEqual(self.counts("pattern_releases", "release_colors", "initial_cells"), (0, 0, 0))

    def test_unknown_release(self):
        first = self.open_sample()
        page = self.browser.get("/")
        missing = self.browser.submit(page.forms["open"], release_id=100000)
        self.assertEqual(missing.status, 404)
        self.assertNotIn("draft", missing.sections)
        self.assertEqual(self.counts("working_strips", "working_cells"), (1, 4))
        current = self.browser.get(f"/drafts/{first.identity('draft')}")
        self.assertEqual(current.layout(), first.layout())

    def test_independent_drafts(self):
        release = self.load_sample()
        first = self.open_sample(release)
        second = self.open_sample(release)
        self.assertNotEqual(first.identity("draft"), second.identity("draft"))
        self.assertEqual(first.layout(), second.layout())
        changed = self.browser.submit(first.forms["color"], slot=1, color="红")
        self.assertEqual(changed.status, 200)
        self.assertEqual(changed.layout()[0], (1, "A", "红", "R"))
        untouched = self.browser.get(f"/drafts/{second.identity('draft')}")
        self.assertEqual(untouched.layout(), second.layout())
        self.assertEqual(untouched.sources(), second.sources())
        self.assertEqual(untouched.version("draft"), 1)
        initial = self.open_sample(release)
        self.assertEqual(initial.layout(), release.layout())
        self.assertEqual(initial.sources(), release.sources())
        self.assertEqual(self.counts("pattern_releases", "initial_cells"), (1, 4))
