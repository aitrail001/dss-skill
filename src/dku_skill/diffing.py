"""Helpers for previewing text and JSON changes."""

from __future__ import annotations

from difflib import unified_diff
import json
from typing import Any


def unified_text_diff(
    before: str,
    after: str,
    *,
    fromfile: str = "before",
    tofile: str = "after",
) -> str:
    """Return a unified diff for two text blobs."""
    return "".join(
        unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=fromfile,
            tofile=tofile,
        )
    )


def json_diff(
    before: Any,
    after: Any,
    *,
    fromfile: str = "before.json",
    tofile: str = "after.json",
) -> str:
    """Return a diff between JSON-serializable objects."""
    before_text = json.dumps(before, indent=2, sort_keys=True) + "\n"
    after_text = json.dumps(after, indent=2, sort_keys=True) + "\n"
    return unified_text_diff(before_text, after_text, fromfile=fromfile, tofile=tofile)


def changed(before: Any, after: Any) -> bool:
    """Return True when two values differ."""
    return before != after

