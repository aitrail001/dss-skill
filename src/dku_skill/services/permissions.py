"""Permission inspection and safe mutation helpers."""

from __future__ import annotations

from typing import Any, Mapping

from ..diffing import json_diff
from ..errors import ValidationError
from ..patching import deep_merge


def _find_callable(target: object, names: list[str]) -> Any | None:
    for name in names:
        method = getattr(target, name, None)
        if callable(method):
            return method
    return None


def _permission_id(item: Any) -> str | None:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for key in ("id", "permissionId", "permission_id", "name"):
            value = item.get(key)
            if isinstance(value, str):
                return value
        return None

    for key in ("id", "permission_id", "name"):
        value = getattr(item, key, None)
        if isinstance(value, str):
            return value
    return None


def _permission_name(item: Any) -> str | None:
    if isinstance(item, dict):
        value = item.get("name") or item.get("label")
        if isinstance(value, str):
            return value
        return None
    return getattr(item, "name", None)


def _permission_raw(permission: Any) -> dict[str, Any]:
    if isinstance(permission, dict):
        return dict(permission)
    if hasattr(permission, "get_raw"):
        raw = permission.get_raw()
        if isinstance(raw, Mapping):
            return dict(raw)
    raise ValidationError(
        "The permission object does not expose raw payload access. "
        "Expected get_raw() returning a mapping."
    )


def _normalize_permission(permission: Any) -> dict[str, Any]:
    if isinstance(permission, dict):
        return {
            "id": permission.get("id") or permission.get("permissionId") or permission.get("name"),
            "name": permission.get("name") or permission.get("label"),
            "type": permission.get("type") or permission.get("permissionType"),
            "principal_type": permission.get("principalType"),
        }

    return {
        "id": _permission_id(permission),
        "name": _permission_name(permission),
        "type": getattr(permission, "type", None),
        "principal_type": getattr(permission, "principal_type", None),
    }


def _normalize_permissions_list(values: list[Any]) -> list[dict[str, Any]]:
    return [
        _normalize_permission(item)
        for item in values
        if _normalize_permission(item) != {}
    ]


class PermissionsService:
    """Permission inventory and guarded patch helper."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self) -> dict[str, Any]:
        getter = _find_callable(
            self.project,
            [
                "list_permissions",
                "list_project_permissions",
                "get_permissions",
            ],
        )
        if getter is None:
            raise ValidationError("Connected project does not expose permissions list method.")

        permissions = getter()
        normalized = _normalize_permissions_list(list(permissions))
        return {
            "project_key": getattr(self.project, "project_key", None),
            "count": len(normalized),
            "permissions": normalized,
        }

    def _resolve_permission(self, permission_id: str) -> Any:
        if not permission_id:
            raise ValidationError("permission_id is required.")

        direct = _find_callable(
            self.project,
            [
                "get_permission",
                "get_project_permission",
                "get_access_control",
                "get_permission_by_id",
            ],
        )
        if direct is not None:
            permission = direct(permission_id)
            if permission is None:
                raise ValidationError(f"Permission '{permission_id}' was not found.")
            return permission

        for item in self._list_values():
            if _permission_id(item) == permission_id:
                return item
        raise ValidationError(f"Permission '{permission_id}' was not found.")

    def _list_values(self) -> list[Any]:
        getter = _find_callable(
            self.project,
            [
                "list_permissions",
                "list_project_permissions",
                "get_permissions",
            ],
        )
        if getter is None:
            raise ValidationError("Connected project does not expose permissions list method.")
        values = getter()
        if not isinstance(values, list):
            raise ValidationError("Permissions list method must return a list.")
        return values

    def get(self, permission_id: str) -> dict[str, Any]:
        permission = self._resolve_permission(permission_id)
        try:
            raw = _permission_raw(permission)
        except ValidationError:
            raw = {}

        return {
            "project_key": getattr(self.project, "project_key", None),
            "permission_id": permission_id,
            "permission": _normalize_permission(permission),
            "raw": raw,
        }

    def patch(self, permission_id: str, patch_data: Mapping[str, Any], *, dry_run: bool = True) -> dict[str, Any]:
        if not isinstance(patch_data, Mapping):
            raise ValidationError("patch_data must be a JSON object.")

        permission = self._resolve_permission(permission_id)
        before = _permission_raw(permission)
        after = deep_merge(before, dict(patch_data))
        changed = after != before
        diff = json_diff(before, after, fromfile=f"{permission_id}:remote", tofile=f"{permission_id}:local")
        result = {
            "project_key": getattr(self.project, "project_key", None),
            "permission_id": permission_id,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        updater = _find_callable(
            self.project,
            [
                "set_permission",
                "set_project_permission",
                "update_permission",
                "upsert_permission",
            ],
        )
        if updater is not None:
            updater(permission_id, after)
            result["applied"] = True
            return result

        if hasattr(permission, "set_raw") and hasattr(permission, "save"):
            permission.set_raw(after)  # type: ignore[call-arg]
            permission.save()  # type: ignore[call-arg]
            result["applied"] = True
            return result

        raise ValidationError(
            "Connected project does not expose a safe permission write method. "
            "Use read-only inspection for the moment."
        )
