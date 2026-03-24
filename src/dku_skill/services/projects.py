"""Project-level services."""

from __future__ import annotations

from typing import Any, Literal

from ..errors import ValidationError
from ..patching import deep_merge
from ..diffing import json_diff


class ProjectsService:
    """Read and mutate DSS project metadata."""

    def __init__(self, client: Any) -> None:
        self.client = client

    def list(self, *, as_type: Literal["listitems", "objects"] = "listitems") -> dict[str, Any]:
        if as_type not in {"listitems", "objects"}:
            raise ValidationError("as_type must be either 'listitems' or 'objects'.")
        try:
            projects = self.client.list_projects()
        except TypeError:
            if as_type != "listitems":
                raise ValidationError("Connected client does not expose list_projects(as_type=...).")
            projects = self.client.list_projects()

        return {
            "as_type": as_type,
            "count": len(projects or []),
            "projects": [
                self._normalize_project_entry(item, as_type=as_type) for item in projects or []
            ],
        }

    def get(self, project_key: str) -> dict[str, Any]:
        if not project_key:
            raise ValidationError("project_key is required.")
        project = self.client.get_project(project_key)
        handle = getattr(project, "get_info", None)
        if callable(handle):
            info = handle()
        else:
            info = {"projectKey": project_key}
        return {
            "project_key": project_key,
            "info": info,
        }

    def rename(self, project_key: str, *, new_name: str, dry_run: bool = True) -> dict[str, Any]:
        if not new_name.strip():
            raise ValidationError("new_name is required.")
        project = self.client.get_project(self._require_project(project_key))
        before = self._read_project_name(project)
        result = {
            "project_key": self._require_project(project_key),
            "new_name": new_name,
            "changed": before != new_name,
            "dry_run": dry_run,
        }
        if dry_run or before == new_name:
            return result
        if not hasattr(project, "set_project_name"):
            raise ValidationError("Connected DSS client does not expose project.rename()/set_project_name().")
        project.set_project_name(new_name)
        result["applied"] = True
        return result

    def settings(self, project_key: str) -> dict[str, Any]:
        project = self.client.get_project(self._require_project(project_key))
        if not hasattr(project, "get_settings"):
            raise ValidationError(f"Project '{project_key}' does not expose get_settings().")
        return {
            "project_key": project_key,
            "settings": project.get_settings(),
        }

    def patch_settings(
        self,
        project_key: str,
        patch: dict[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        project = self.client.get_project(self._require_project(project_key))
        if not hasattr(project, "get_settings"):
            raise ValidationError(f"Project '{project_key}' does not expose get_settings().")
        if not isinstance(patch, dict):
            raise ValidationError("project settings patch must be a JSON object.")
        settings = project.get_settings()
        before = dict(settings)
        after = deep_merge(before, patch)
        diff = json_diff(before, after, fromfile=f"{project_key}:remote", tofile=f"{project_key}:local")
        changed = before != after
        result = {
            "project_key": project_key,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result
        if hasattr(project, "set_settings") and callable(project.set_settings):
            project.set_settings(after)
            project.save_settings()
            result["applied"] = True
            return result
        raise ValidationError(f"Project '{project_key}' does not expose set_settings().")

    def members(self, project_key: str) -> dict[str, Any]:
        project = self.client.get_project(self._require_project(project_key))
        if hasattr(project, "list_users"):
            users = project.list_users()
        elif hasattr(project, "get_users"):
            users = project.get_users()
        else:
            raise ValidationError(f"Project '{project_key}' does not expose membership APIs.")
        return {
            "project_key": project_key,
            "member_count": len(users or []),
            "members": list(users or []),
        }

    def _require_project(self, project_key: str) -> str:
        if not project_key:
            raise ValidationError("project_key is required.")
        return project_key

    def _normalize_project_entry(self, entry: Any, *, as_type: str) -> dict[str, Any]:
        if isinstance(entry, dict):
            return {
                "project_key": entry.get("projectKey") or entry.get("project_key"),
                "project_name": entry.get("name") or entry.get("project_name") or entry.get("projectName"),
                "raw": entry,
            }
        if as_type == "objects":
            return {
                "project_key": getattr(entry, "project_key", None),
                "project_name": getattr(entry, "name", None),
                "raw": entry,
            }
        return {"project_key": str(entry), "project_name": None, "raw": entry}

    def _read_project_name(self, project: Any) -> str:
        if hasattr(project, "name"):
            value = getattr(project, "name")
            if isinstance(value, str):
                return value
        if hasattr(project, "get_info"):
            info = project.get_info()
            if isinstance(info, dict):
                return str(info.get("name", ""))
        return ""
