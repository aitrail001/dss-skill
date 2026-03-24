"""Managed folder helpers."""

from __future__ import annotations

from typing import Any, Literal, Mapping

from ..diffing import json_diff
from ..patching import deep_merge
from ..errors import ValidationError


class ManagedFoldersService:
    """Safe create/read/update wrappers for DSS managed folders."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self, *, as_type: Literal["listitems", "objects"] = "listitems") -> dict[str, Any]:
        if as_type not in {"listitems", "objects"}:
            raise ValidationError("as_type must be either 'listitems' or 'objects'.")
        if not hasattr(self.project, "list_managed_folders"):
            raise ValidationError("Connected project does not expose list_managed_folders().")
        folders = self.project.list_managed_folders()
        if as_type == "objects":
            return {
                "project_key": self.project.project_key,
                "as_type": as_type,
                "managed_folders": [self._normalize_folder_entry(item) for item in folders],
            }

        return {
            "project_key": self.project.project_key,
            "as_type": as_type,
            "managed_folders": [
                {
                    "id": _folder_id(item),
                    "name": _folder_id(item),
                    "project_key": self.project.project_key,
                }
                for item in folders
            ],
        }

    def get(self, folder_path: str) -> dict[str, Any]:
        if not folder_path:
            raise ValidationError("folder_path is required.")
        if not hasattr(self.project, "get_managed_folder"):
            raise ValidationError("Connected project does not expose get_managed_folder().")
        folder = self.project.get_managed_folder(folder_path)
        raw = self._folder_raw(folder)
        return {
            "project_key": self.project.project_key,
            "folder_path": folder_path,
            "raw": raw,
        }

    def patch(
        self,
        folder_path: str,
        patch_data: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        if not folder_path:
            raise ValidationError("folder_path is required.")
        folder = self.get(folder_path)
        if not isinstance(folder.get("raw"), Mapping):
            raise ValidationError("Managed folder raw payload is not a JSON mapping.")
        before = dict(folder["raw"])
        after = deep_merge(before, patch_data)
        result = {
            "project_key": self.project.project_key,
            "folder_path": folder_path,
            "changed": before != after,
            "dry_run": dry_run,
            "diff": json_diff(before, after),
        }
        if dry_run or before == after:
            return result

        managed = self.project.get_managed_folder(folder_path)
        if hasattr(managed, "set_raw"):
            managed.set_raw(dict(after))
        elif hasattr(managed, "save") and hasattr(managed, "raw"):
            managed.raw.update(after)
        elif hasattr(managed, "write"):
            managed.write(str(after))
        else:
            raise ValidationError("Managed folder object does not expose write/save/update methods.")

        if hasattr(managed, "save"):
            managed.save()
        result["applied"] = True
        return result

    def _normalize_folder_entry(self, entry: Any) -> dict[str, Any]:
        if isinstance(entry, dict):
            folder_id = entry.get("id") or entry.get("path") or entry.get("name")
            return {"id": folder_id, "name": folder_id, "raw": entry}
        return {"id": getattr(entry, "id", None), "name": getattr(entry, "name", None), "raw": entry}

    def _folder_raw(self, folder: Any) -> dict[str, Any] | None:
        if isinstance(folder, Mapping):
            return dict(folder)
        if hasattr(folder, "get_raw"):
            return folder.get_raw()
        if hasattr(folder, "raw") and isinstance(folder.raw, Mapping):
            return dict(folder.raw)
        return None


def _folder_id(item: Any) -> Any:
    if isinstance(item, dict):
        return item.get("id") or item.get("path") or item.get("name")
    return getattr(item, "id", None) or getattr(item, "path", None) or getattr(item, "name", None)
