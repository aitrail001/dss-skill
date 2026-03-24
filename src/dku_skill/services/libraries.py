"""Project library operations."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from ..diffing import unified_text_diff


class LibrariesService:
    """Read and write project library files with diff previews."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self, path: str = "/") -> dict[str, Any]:
        library = self.project.get_library()
        items = library.list(path)
        return {
            "project_key": self.project.project_key,
            "path": _normalize_path(path),
            "items": [
                {
                    "name": item.name,
                    "path": item.path,
                    "type": "folder" if getattr(item, "children", None) is not None else "file",
                }
                for item in items
            ],
        }

    def read(self, path: str) -> dict[str, Any]:
        library = self.project.get_library()
        normalized = _normalize_path(path)
        file_handle = library.get_file(normalized)
        if file_handle is None:
            raise FileNotFoundError(f"Library file not found: {normalized}")
        content = file_handle.read()
        return {
            "project_key": self.project.project_key,
            "path": normalized,
            "content": content,
        }

    def write(self, path: str, content: str, *, dry_run: bool = True) -> dict[str, Any]:
        library = self.project.get_library()
        normalized = _normalize_path(path)
        existing = library.get_file(normalized)
        before = existing.read() if existing is not None else ""
        diff = unified_text_diff(
            before,
            content,
            fromfile=f"{normalized}:remote",
            tofile=f"{normalized}:local",
        )
        changed = before != content
        result = {
            "project_key": self.project.project_key,
            "path": normalized,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        if existing is None:
            folder = _ensure_parent_folder(library, normalized)
            existing = folder.add_file(PurePosixPath(normalized).name)
        existing.write(content)
        result["applied"] = True
        return result


def _normalize_path(path: str) -> str:
    cleaned = PurePosixPath("/" + path.lstrip("/")).as_posix()
    return "/" if cleaned == "/." else cleaned


def _ensure_parent_folder(library: Any, path: str) -> Any:
    parent = PurePosixPath(path).parent.as_posix()
    if parent in {"", "."}:
        parent = "/"
    folder = library.get_folder(parent)
    if folder is not None:
        return folder

    current = library.get_folder("/")
    assert current is not None
    for part in [segment for segment in parent.strip("/").split("/") if segment]:
        next_folder = current.get_folder(part)
        if next_folder is None:
            next_folder = current.add_folder(part)
        current = next_folder
    return current

