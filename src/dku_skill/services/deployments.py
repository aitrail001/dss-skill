"""Deployment-oriented read/list helpers."""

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
            "id": item.get("id") or item.get("applicationId") or item.get("name"),
            "name": item.get("name") or item.get("id"),
            "type": item.get("type"),
            "state": item.get("state") or item.get("status"),
        }

    return {
        "id": getattr(item, "id", None) or getattr(item, "name", None),
        "name": getattr(item, "name", None),
        "type": getattr(item, "type", None),
        "state": getattr(item, "state", None) or getattr(item, "status", None),
    }


class DeploymentsService:
    """Read-only deployment helpers with optional safe mutating wrappers."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list_applications(self) -> dict[str, Any]:
        listing = _find_callable(
            self.project,
            ["list_deployments", "list_deployment_applications", "list_applications"],
        )
        if listing is None:
            raise ValidationError("Connected project does not expose deployment list method.")

        items = listing()
        normalized = [_normalize_entry(item) for item in items]
        return {
            "project_key": getattr(self.project, "project_key", None),
            "applications": normalized,
            "count": len(normalized),
        }

    def get(self, application_id: str) -> dict[str, Any]:
        if not application_id:
            raise ValidationError("application_id is required.")
        getter = _find_callable(
            self.project,
            ["get_deployment", "get_deployment_application", "get_application"],
        )
        if getter is None:
            raise ValidationError("Connected project does not expose deployment get method.")

        item = getter(application_id)
        if hasattr(item, "get_status"):
            status = item.get_status()
        elif hasattr(item, "status"):
            status = getattr(item, "status")
        else:
            status = None
        settings = item.get_raw() if hasattr(item, "get_raw") else None
        return {
            "project_key": getattr(self.project, "project_key", None),
            "application_id": application_id,
            "application": _normalize_entry(item),
            "status": status,
            "settings": settings,
        }

    def set_status(self, application_id: str, status: str, *, dry_run: bool = True) -> dict[str, Any]:
        if not application_id:
            raise ValidationError("application_id is required.")
        if not status:
            raise ValidationError("status is required.")
        if dry_run:
            return {
                "project_key": getattr(self.project, "project_key", None),
                "application_id": application_id,
                "status": status,
                "dry_run": True,
            }

        updater = _find_callable(self.project, ["set_deployment_status", "set_application_status"])
        if updater is None:
            raise ValidationError("Connected project does not expose deployment status update API.")
        updater(application_id, status)
        return {
            "project_key": getattr(self.project, "project_key", None),
            "application_id": application_id,
            "status": status,
            "applied": True,
            "dry_run": False,
        }
