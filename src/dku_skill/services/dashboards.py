"""Dashboard inventory helpers."""

from __future__ import annotations

from typing import Any

from ..errors import ValidationError


def _find_callable(target: object, names: list[str]) -> Any | None:
    for name in names:
        method = getattr(target, name, None)
        if callable(method):
            return method
    return None


def _normalize_entry(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return {
            "id": item.get("id") or item.get("dashboardId") or item.get("name"),
            "name": item.get("name") or item.get("id"),
            "type": item.get("type") or item.get("dashboardType"),
            "owner": item.get("owner") or item.get("ownerId"),
        }

    return {
        "id": getattr(item, "id", None) or getattr(item, "name", None),
        "name": getattr(item, "name", None),
        "type": getattr(item, "type", None),
        "owner": getattr(item, "owner", None),
    }


class DashboardsService:
    """Dashboard read helpers and controlled mutation wrappers."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self) -> dict[str, Any]:
        listing = _find_callable(
            self.project,
            ["list_dashboards", "get_dashboards", "dashboards"],
        )
        if listing is None:
            raise ValidationError("Connected project does not expose dashboard list method.")

        items = listing() if callable(listing) else listing
        normalized = [_normalize_entry(item) for item in items]
        return {
            "project_key": getattr(self.project, "project_key", None),
            "dashboards": normalized,
            "count": len(normalized),
        }

    def get(self, dashboard_id: str) -> dict[str, Any]:
        if not dashboard_id:
            raise ValidationError("dashboard_id is required.")
        getter = _find_callable(
            self.project,
            ["get_dashboard", "get_dashboards", "dashboard"],
        )
        if getter is None:
            raise ValidationError("Connected project does not expose dashboard get method.")

        dashboard = getter(dashboard_id)
        settings = dashboard.get_raw() if hasattr(dashboard, "get_raw") else None
        return {
            "project_key": getattr(self.project, "project_key", None),
            "dashboard_id": dashboard_id,
            "dashboard": _normalize_entry(dashboard),
            "settings": settings,
        }

    def set_tags(self, dashboard_id: str, tags: list[str], *, dry_run: bool = True) -> dict[str, Any]:
        if not dashboard_id:
            raise ValidationError("dashboard_id is required.")
        if not isinstance(tags, list):
            raise ValidationError("tags must be a list of strings.")

        if dry_run:
            return {
                "project_key": getattr(self.project, "project_key", None),
                "dashboard_id": dashboard_id,
                "tags": tags,
                "dry_run": True,
            }

        setter = _find_callable(self.project, ["set_dashboard_tags", "update_dashboard_tags"])
        if setter is None:
            raise ValidationError("Connected project does not expose dashboard tag update API.")
        setter(dashboard_id, tags)
        return {
            "project_key": getattr(self.project, "project_key", None),
            "dashboard_id": dashboard_id,
            "tags": tags,
            "dry_run": False,
            "applied": True,
        }
