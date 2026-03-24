from __future__ import annotations

import unittest
from pathlib import Path

from dku_skill.reference_catalog import validate_reference_file, validate_reference_root


class ReferenceCatalogTests(unittest.TestCase):
    """Reference-document validation coverage."""

    def setUp(self) -> None:
        self.reference_dir = Path(".agents/skills/dataiku-dss-dev/references")

    def test_reference_file_has_required_fields(self) -> None:
        issues = validate_reference_root(self.reference_dir)
        self.assertEqual({}, issues, f"Reference validation issues: {issues}")

    def test_reference_map_includes_component_tiers_and_order(self) -> None:
        doc_index_issues = validate_reference_file(
            self.reference_dir / "00-doc-index.md"
        )
        self.assertNotIn(
            "Missing required field: Component Stage Map",
            doc_index_issues,
            f"Doc index map issues: {doc_index_issues}",
        )
        self.assertNotIn(
            "Component Stage Map items must be ordered integers starting at 1",
            doc_index_issues,
            f"Doc index map issues: {doc_index_issues}",
        )

    def test_reference_file_validation_exposes_missing_fields(self) -> None:
        with self.subTest("invalid marker payload"):
            issues = validate_reference_file(Path("tests/__init__.py"))
            self.assertIn("Missing required field: Target DSS version", issues)
