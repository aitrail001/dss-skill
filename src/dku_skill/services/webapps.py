"""Existing webapp operations."""

from __future__ import annotations

from typing import Any, Literal, Mapping

from ..diffing import json_diff
from ..patching import deep_merge
from ..errors import DSSOperationError, ValidationError


class WebappsService:
    """Inspect and control DSS webapps."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self, *, as_type: Literal["listitems", "objects"] = "listitems") -> dict[str, Any]:
        if as_type not in {"listitems", "objects"}:
            raise ValidationError("as_type must be either 'listitems' or 'objects'.")
        try:
            webapps = self.project.list_webapps(as_type=as_type)
        except TypeError:
            if as_type != "listitems":
                raise ValidationError("The connected DSS client does not support the list_webapps(as_type=...) mode.")
            webapps = self.project.list_webapps()
        normalized = [
            self._normalize_webapp_entry(item, project_key=self.project.project_key, as_type=as_type)
            for item in webapps
        ]
        return {
            "project_key": self.project.project_key,
            "as_type": as_type,
            "webapps": normalized,
        }

    def get(self, webapp_id: str) -> dict[str, Any]:
        webapp = self.project.get_webapp(webapp_id)
        settings = webapp.get_settings().get_raw()
        state = self._extract_state(webapp.get_state())
        return {
            "project_key": self.project.project_key,
            "webapp_id": webapp_id,
            "settings": settings,
            "state": state,
        }

    def get_state(self, webapp_id: str) -> dict[str, Any]:
        webapp = self.project.get_webapp(webapp_id)
        return {
            "project_key": self.project.project_key,
            "webapp_id": webapp_id,
            "state": self._extract_state(webapp.get_state()),
        }

    def get_backend_client(self, webapp_id: str) -> dict[str, Any]:
        webapp = self.project.get_webapp(webapp_id)
        backend = webapp.get_backend_client()
        state = self._extract_state(webapp.get_state())
        base_url = getattr(backend, "base_url", None)
        if base_url is None:
            raise DSSOperationError(
                "Webapp backend client does not expose base_url. Check the webapp backend API support."
            )
        return {
            "project_key": self.project.project_key,
            "webapp_id": webapp_id,
            "base_url": base_url,
            "state": state,
            "has_session": hasattr(backend, "session"),
        }

    def create(
        self,
        *,
        name: str,
        webapp_type: str,
        initial_settings: Mapping[str, Any] | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        """Create a webapp if the connected DSS build advertises POST for the webapp collection."""
        if not self._supports_create():
            result = {
                "project_key": self.project.project_key,
                "name": name,
                "type": webapp_type,
                "dry_run": dry_run,
                "supports_create": False,
                "changed": False,
                "error": (
                    "Webapp creation is not exposed via DSS API in the current build; use DSS UI or "
                    "project templates, then manage the app via this skill."
                ),
            }
            if dry_run:
                return result
            raise DSSOperationError(result["error"])

        payload: dict[str, Any] = {"name": name, "type": webapp_type}
        if initial_settings:
            payload.update(dict(initial_settings))

        result = {
            "project_key": self.project.project_key,
            "name": name,
            "type": webapp_type,
            "dry_run": dry_run,
            "supports_create": True,
            "payload": payload,
            "changed": True,
        }
        if dry_run:
            return result

        created = self.project.client._perform_json(
            "POST",
            "/projects/%s/webapps/" % self.project.project_key,
            body=payload,
        )
        result["applied"] = True
        result["raw"] = created
        if isinstance(created, dict):
            result["webapp_id"] = created.get("id")
        return result

    def patch(
        self,
        webapp_id: str,
        patch_data: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        webapp = self.project.get_webapp(webapp_id)
        settings = webapp.get_settings()
        before = settings.get_raw()
        after = deep_merge(before, dict(patch_data))
        diff = json_diff(before, after, fromfile=f"{webapp_id}:remote", tofile=f"{webapp_id}:local")
        changed = before != after
        result = {
            "project_key": self.project.project_key,
            "webapp_id": webapp_id,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        current = settings.get_raw()
        current.clear()
        current.update(after)
        settings.save()
        result["applied"] = True
        return result

    def restart(self, webapp_id: str, *, wait: bool = True, dry_run: bool = True) -> dict[str, Any]:
        webapp = self.project.get_webapp(webapp_id)
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "webapp_id": webapp_id,
                "changed": True,
                "dry_run": True,
            }
        future = webapp.start_or_restart_backend()
        result = self._wait_for_future(future) if wait else None
        return {
            "project_key": self.project.project_key,
            "webapp_id": webapp_id,
            "changed": True,
            "applied": True,
            "waited": wait,
            "result": result,
        }

    def stop(self, webapp_id: str, *, wait: bool = True, dry_run: bool = True) -> dict[str, Any]:
        webapp = self.project.get_webapp(webapp_id)
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "webapp_id": webapp_id,
                "changed": True,
                "dry_run": True,
            }
        future = webapp.stop_backend()
        result = self._wait_for_future(future) if wait else None
        return {
            "project_key": self.project.project_key,
            "webapp_id": webapp_id,
            "changed": True,
            "applied": True,
            "waited": wait,
            "result": result,
        }

    def smoke(
        self,
        webapp_id: str,
        *,
        path: str = "/",
        timeout_seconds: int = 30,
    ) -> dict[str, Any]:
        return self.call_backend(
            webapp_id,
            path=path,
            method="GET",
            timeout_seconds=timeout_seconds,
            dry_run=False,
        )

    def call_backend(
        self,
        webapp_id: str,
        *,
        path: str,
        method: str = "GET",
        payload: Mapping[str, Any] | None = None,
        timeout_seconds: int = 30,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        webapp = self.project.get_webapp(webapp_id)
        backend = webapp.get_backend_client()
        session = getattr(backend, "session", None)
        if session is None:
            raise DSSOperationError("No backend session exposed for webapp backend call.")
        if not hasattr(backend, "url_for_path"):
            raise DSSOperationError("Backend client does not expose url_for_path().")

        normalized_method = method.upper()
        if normalized_method not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}:
            raise ValidationError(f"Unsupported webapp backend method: {method!r}.")

        normalized_path = path or "/"
        result = {
            "project_key": self.project.project_key,
            "webapp_id": webapp_id,
            "path": normalized_path,
            "method": normalized_method,
            "dry_run": dry_run,
        }
        if payload is not None:
            result["payload"] = dict(payload)

        if dry_run:
            return result

        url = backend.url_for_path(normalized_path)
        if normalized_method == "GET":
            response = session.get(url, timeout=timeout_seconds)
        elif normalized_method == "HEAD":
            response = session.head(url, timeout=timeout_seconds)
        elif normalized_method == "POST":
            response = session.post(url, json=dict(payload) if payload else None, timeout=timeout_seconds)
        elif normalized_method == "PUT":
            response = session.put(url, json=dict(payload) if payload else None, timeout=timeout_seconds)
        elif normalized_method == "PATCH":
            response = session.patch(url, json=dict(payload) if payload else None, timeout=timeout_seconds)
        elif normalized_method == "OPTIONS":
            response = session.options(url, timeout=timeout_seconds) if hasattr(session, "options") else session.get(url, timeout=timeout_seconds)
        else:
            response = session.delete(url, timeout=timeout_seconds)

        content = str(getattr(response, "text", ""))[:500]
        result.update(
            {
                "status_code": getattr(response, "status_code", None),
                "ok": getattr(response, "ok", None),
                "text_preview": content,
                "content_type": getattr(response, "headers", {}).get("content-type")
                if isinstance(getattr(response, "headers", None), dict)
                else None,
            }
        )
        return result

    def _supports_create(self) -> bool:
        response = self.project.client._perform_http(
            "OPTIONS",
            "/projects/%s/webapps/" % self.project.project_key,
        )
        allowed = response.headers.get("Allow", "")
        methods = {method.strip().upper() for method in allowed.split(",") if method.strip()}
        return "POST" in methods

    @staticmethod
    def _extract_state(state: Any) -> dict[str, Any]:
        if isinstance(state, Mapping):
            return {
                "raw": state,
                "running": state.get("running") if isinstance(state.get("running"), bool) else None,
            }
        running = getattr(state, "running", None)
        if callable(running):  # pragma: no cover - defensive for unusual state object
            running = running()
        return {
            "raw": getattr(state, "state", None),
            "running": running,
        }

    @staticmethod
    def _normalize_webapp_entry(item: Any, *, project_key: str, as_type: str) -> dict[str, Any]:
        if as_type == "objects":
            to_webapp = getattr(item, "to_webapp", None)
            if callable(to_webapp):
                item = to_webapp()
        if isinstance(item, Mapping):
            return {
                "id": item.get("id"),
                "name": item.get("name"),
                "project_key": item.get("projectKey", item.get("project_key", project_key)),
            }
        return {
            "id": getattr(item, "id", None),
            "name": getattr(item, "name", None),
            "project_key": getattr(item, "project_key", project_key),
        }

    @staticmethod
    def _wait_for_future(future: Any) -> Any:
        if hasattr(future, "wait_for_result"):
            return future.wait_for_result()
        if hasattr(future, "result"):
            return future.result
        return None
