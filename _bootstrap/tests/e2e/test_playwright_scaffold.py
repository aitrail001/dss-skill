from __future__ import annotations

import os
import unittest


class PlaywrightScaffoldTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("DKU_E2E") == "1", "Set DKU_E2E=1 to enable browser E2E scaffolding.")
    def test_playwright_placeholder(self) -> None:
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            self.skipTest(f"Playwright is not installed: {exc}")
        self.assertTrue(True)

