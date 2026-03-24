from __future__ import annotations

import unittest

from dku_skill.patching import deep_merge


class PatchingTests(unittest.TestCase):
    def test_deep_merge_preserves_unpatched_nested_keys(self) -> None:
        merged = deep_merge(
            {"params": {"a": 1, "nested": {"x": 1, "y": 2}}},
            {"params": {"nested": {"y": 9}, "b": 2}},
        )
        self.assertEqual(
            merged,
            {"params": {"a": 1, "nested": {"x": 1, "y": 9}, "b": 2}},
        )

    def test_deep_merge_replaces_non_dict_values(self) -> None:
        merged = deep_merge({"params": {"items": [1, 2]}}, {"params": {"items": [3]}})
        self.assertEqual(merged["params"]["items"], [3])

