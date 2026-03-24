"""Connection discovery helpers."""

from __future__ import annotations

from typing import Any

from ..errors import ValidationError


class ConnectionsService:
    """Read-only connection helpers for safe connectivity visibility."""

    def __init__(self, client: Any) -> None:
        self.client = client

    def list(self, *, include_details: bool = True) -> dict[str, Any]:
        if not hasattr(self.client, "list_connections"):
            raise ValidationError("Connected client does not expose list_connections().")
        try:
            items = self.client.list_connections(include_details=include_details)
        except TypeError:
            items = self.client.list_connections()
        return {
            "count": len(items),
            "include_details": include_details,
            "connections": self._normalize_connections(items),
        }

    def get(self, connection_name: str) -> dict[str, Any]:
        if not connection_name:
            raise ValidationError("connection_name is required.")
        if not hasattr(self.client, "get_connection"):
            raise ValidationError("Connected client does not expose get_connection().")
        connection = self.client.get_connection(connection_name)
        info = connection if isinstance(connection, dict) else getattr(connection, "get_info", lambda: {})()
        if hasattr(connection, "get_info"):
            info = connection.get_info()
        return {
            "connection_name": connection_name,
            "info": info,
        }

    @staticmethod
    def _normalize_connections(items: list[Any]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for item in items:
            if isinstance(item, dict):
                normalized.append(
                    {
                        "name": item.get("name") or item.get("id") or item.get("connection"),
                        "raw": item,
                    }
                )
            else:
                normalized.append(
                    {
                        "name": getattr(item, "name", None),
                        "raw": item,
                    }
                )
        return normalized
