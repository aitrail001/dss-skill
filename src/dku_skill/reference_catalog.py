"""Helpers for validating Dataiku reference documentation files."""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict
import re


class ReferenceFileIssues(TypedDict, total=False):
    """Validation findings for a single reference file."""

    path: str
    missing_required_fields: list[str]
    missing_source_urls: bool
    missing_method_bullets: bool


REQUIRED_MARKERS = (
    r"^-\s*Target DSS version:\s*.*$",
    r"^-\s*Last verified:\s*.*$",
    r"^-\s*Official source URLs:\s*$",
)
REQUIRED_SECTION_MARKERS = (
    r"^##\s+Local summary\s*$",
    r"^##\s+Offline execution mode\s*$",
    r"^##\s+Internet refresh policy\s*$",
)
REQUIRED_MAP_MARKER = r"^-\s*Component Stage Map:\s*$"

COMPONENT_MAP_FILES = {"00-doc-index.md"}


def collect_reference_paths(root: str | Path) -> list[Path]:
    """Return sorted markdown files from the reference root."""
    root_path = Path(root)
    if not root_path.exists():
        raise FileNotFoundError(f"Reference root not found: {root_path}")
    return sorted(root_path.glob("*.md"))


def validate_reference_file(path: str | Path) -> list[str]:
    """Validate a single reference file has required metadata and method cues.

    Args:
    path: path to a markdown reference file.

    Returns:
        A list of human-readable validation issues. Empty when valid.
    """
    text = Path(path).read_text(encoding="utf-8")
    issues: list[str] = []
    markers = [re.compile(pattern, re.MULTILINE) for pattern in REQUIRED_MARKERS]
    if not markers[0].search(text):
        issues.append("Missing required field: Target DSS version")
    if not markers[1].search(text):
        issues.append("Missing required field: Last verified")
    if not markers[2].search(text):
        issues.append("Missing required field: Official source URLs")
    for section_pattern, section_name in (
        (REQUIRED_SECTION_MARKERS[0], "Local summary"),
        (REQUIRED_SECTION_MARKERS[1], "Offline execution mode"),
        (REQUIRED_SECTION_MARKERS[2], "Internet refresh policy"),
    ):
        if not re.compile(section_pattern, re.MULTILINE).search(text):
            issues.append(f"Missing required section: {section_name}")
    if Path(path).name in COMPONENT_MAP_FILES:
        if not re.compile(REQUIRED_MAP_MARKER, re.MULTILINE).search(text):
            issues.append("Missing required field: Component Stage Map")
        elif not _has_ordered_component_map(text):
            issues.append("Component Stage Map items must be ordered integers starting at 1")

    if not _has_method_bullets(text):
        issues.append("Missing at least one documented method/API bullet")

    return issues


def validate_reference_root(root: str | Path) -> dict[str, list[str]]:
    """Validate all markdown reference files under a root directory."""
    results: dict[str, list[str]] = {}
    for reference_path in collect_reference_paths(root):
        issues = validate_reference_file(reference_path)
        if issues:
            results[str(reference_path)] = issues
    return results


def _has_ordered_component_map(text: str) -> bool:
    """Return True when the component map entries are sorted by increasing integers."""
    in_map = False
    indexes: list[int] = []
    for line in text.splitlines():
        if re.match(r"^-\s*Component Stage Map:\s*$", line):
            in_map = True
            continue
        if in_map:
            if line.startswith("- "):
                break
            if not line.strip():
                continue
            if line.startswith("  - "):
                match = re.match(r"^\s*-\s*(\d+)\.\s+", line)
                if match:
                    indexes.append(int(match.group(1)))
                else:
                    return False
            else:
                # end of map block when indentation changes
                break

    if not indexes:
        return False
    return indexes == list(range(1, len(indexes) + 1))


def _has_method_bullets(text: str) -> bool:
    """Return True when markdown contains at least one API/method bullet."""
    for line in text.splitlines():
        normalized = line.strip()
        if normalized.startswith("-") and "`" in normalized:
            return True
    return False
