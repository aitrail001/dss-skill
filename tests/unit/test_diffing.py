from __future__ import annotations

import unittest

from dku_skill.diffing import changed, json_diff, unified_text_diff


class DiffingTests(unittest.TestCase):
    def test_unified_text_diff_reports_changes(self) -> None:
        diff = unified_text_diff("a\n", "b\n", fromfile="before", tofile="after")
        self.assertIn("--- before", diff)
        self.assertIn("+++ after", diff)
        self.assertIn("-a", diff)
        self.assertIn("+b", diff)

    def test_json_diff_reports_nested_changes(self) -> None:
        diff = json_diff({"a": 1}, {"a": 2})
        self.assertIn('"a": 1', diff)
        self.assertIn('"a": 2', diff)

    def test_changed_compares_values(self) -> None:
        self.assertTrue(changed("old", "new"))
        self.assertFalse(changed({"a": 1}, {"a": 1}))

