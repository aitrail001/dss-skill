#!/usr/bin/env python3
"""Thin launcher for the local dku-skill CLI."""

from __future__ import annotations

import sys

from dku_skill.cli import main


if __name__ == "__main__":
    sys.exit(main())

