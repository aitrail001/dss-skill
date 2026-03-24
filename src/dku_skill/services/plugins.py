"""Plugin operations."""

from __future__ import annotations

from typing import Any, Mapping
from uuid import uuid4

from ..diffing import json_diff
from ..patching import deep_merge
from ..errors import DSSOperationError, ValidationError


class PluginsService:
    """Install, inspect and patch DSS plugins through documented APIs."""

    def __init__(self, client: Any) -> None:
        self.client = client

    def list(self) -> dict[str, Any]:
        if not hasattr(self.client, "list_plugins"):
            raise ValidationError("The connected DSS client does not expose list_plugins().")
        plugins = self.client.list_plugins()
        return {
            "plugins": [self._normalize_plugin_entry(plugin) for plugin in plugins],
            "count": len(plugins),
        }

    def install_from_store(
        self,
        *,
        plugin_id: str,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        if not plugin_id:
            raise ValidationError("plugin_id is required for plugin store installs.")
        if not hasattr(self.client, "install_plugin_from_store"):
            raise ValidationError("The connected DSS client does not expose install_plugin_from_store().")

        result = {
            "plugin_id": plugin_id,
            "source": "store",
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
        }
        if dry_run:
            return result

        future = self.client.install_plugin_from_store(plugin_id)
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def install_from_git(
        self,
        *,
        repository_url: str,
        checkout: str = "master",
        subpath: str | None = None,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        if not repository_url:
            raise ValidationError("repository_url is required for Git installs.")
        if not hasattr(self.client, "install_plugin_from_git"):
            raise ValidationError("The connected DSS client does not expose install_plugin_from_git().")

        result = {
            "plugin_id": None,
            "repository_url": repository_url,
            "checkout": checkout,
            "subpath": subpath,
            "source": "git",
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
        }
        if dry_run:
            return result

        future = self.client.install_plugin_from_git(
            repository_url,
            checkout=checkout,
            subpath=subpath,
        )
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "plugin_id": wait_result.get("pluginId") if isinstance(wait_result, dict) else None,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def install_from_archive(
        self,
        *,
        fp: Any,
        wait: bool = False,
        dry_run: bool = True,
        as_future: bool = True,
    ) -> dict[str, Any]:
        if fp is None:
            raise ValidationError("An archive file-like object is required for archive installs.")

        if not hasattr(self.client, "start_install_plugin_from_archive") and not hasattr(
            self.client,
            "install_plugin_from_archive",
        ):
            raise ValidationError(
                "The connected DSS client does not expose install_plugin_from_archive() or"
                " start_install_plugin_from_archive()."
            )

        result: dict[str, Any] = {
            "source": "archive",
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
            "async_hint": as_future,
        }
        if dry_run:
            return result

        if hasattr(self.client, "start_install_plugin_from_archive"):
            future = self.client.start_install_plugin_from_archive(fp)
        elif as_future:
            future = self.client.install_plugin_from_archive(fp)
        else:
            # Some deployments block async helper; best effort sync path for compatibility.
            result["result"] = self._result_from_install(self.client.install_plugin_from_archive(fp))
            return {
                **result,
                "applied": True,
                "future": None,
            }

        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "plugin_id": wait_result.get("pluginId") if isinstance(wait_result, dict) else None,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def get(self, plugin_id: str) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        return {
            "plugin_id": plugin_id,
            "settings": self._safe_get_raw(plugin, "get_settings", plugin_id),
        }

    def delete(
        self,
        plugin_id: str,
        *,
        force: bool = False,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "delete"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose delete().")
        result = {
            "plugin_id": plugin_id,
            "force": force,
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
        }
        if dry_run:
            return result

        future = plugin.delete(force=force)
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def list_usages(self, plugin_id: str, *, project_key: str | None = None) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "list_usages"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose list_usages().")
        if project_key:
            usages = plugin.list_usages(project_key=project_key)
        else:
            usages = plugin.list_usages()
        return {
            "plugin_id": plugin_id,
            "project_key": project_key,
            "usages": self._as_usages_data(usages),
        }

    def get_settings(self, plugin_id: str) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "get_settings"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose get_settings().")
        return {
            "plugin_id": plugin_id,
            "settings": self._safe_get_raw(plugin, "get_settings", plugin_id),
        }

    def patch_settings(
        self,
        plugin_id: str,
        patch_data: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        settings = self._settings_object(plugin, "get_settings", plugin_id)
        before = settings.get_raw()
        after = deep_merge(before, dict(patch_data))
        diff = json_diff(before, after, fromfile=f"{plugin_id}:remote", tofile=f"{plugin_id}:local")
        changed = before != after
        result = {
            "plugin_id": plugin_id,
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
        return {
            **result,
            "applied": True,
        }

    def get_project_settings(self, plugin_id: str, *, project_key: str | None = None) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "get_project_settings"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose get_project_settings().")
        settings = plugin.get_project_settings(project_key) if project_key is not None else plugin.get_project_settings()
        raw = settings.get_raw()
        return {
            "plugin_id": plugin_id,
            "project_key": project_key,
            "settings": raw,
        }

    def patch_project_settings(
        self,
        plugin_id: str,
        patch_data: Mapping[str, Any],
        *,
        project_key: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "get_project_settings"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose get_project_settings().")
        if project_key is None:
            raise ValidationError("project_key is required for project-level plugin settings patch")

        settings = plugin.get_project_settings(project_key)
        before = settings.get_raw()
        after = deep_merge(before, dict(patch_data))
        diff = json_diff(before, after, fromfile=f"{plugin_id}:{project_key}:remote", tofile=f"{plugin_id}:{project_key}:local")
        changed = before != after
        result = {
            "plugin_id": plugin_id,
            "project_key": project_key,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        current = settings.get_raw()
        current.clear()
        current.update(after)
        settings.save() if hasattr(settings, "save") else settings.start_save()
        return {
            **result,
            "applied": True,
        }

    def list_files(self, plugin_id: str) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "list_files"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose list_files().")
        files = plugin.list_files()
        return {
            "plugin_id": plugin_id,
            "files": files,
            "count": len(files),
        }

    def get_file(self, plugin_id: str, *, path: str) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "get_file"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose get_file().")
        stream = plugin.get_file(path)
        payload = stream.read()
        try:
            text = payload.decode("utf-8") if isinstance(payload, bytes) else str(payload)
        except Exception as exc:  # pragma: no cover - defensive for unusual stream behavior
            raise ValidationError(f"Failed to read plugin file '{path}'.") from exc
        return {
            "plugin_id": plugin_id,
            "path": path,
            "size": len(payload) if hasattr(payload, "__len__") else None,
            "content": text,
        }

    def put_file(
        self,
        plugin_id: str,
        *,
        path: str,
        fp: Any,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if fp is None:
            raise ValidationError("A local file-like object is required for plugin file put.")
        if not hasattr(plugin, "put_file"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose put_file().")
        result = {
            "plugin_id": plugin_id,
            "path": path,
            "changed": True,
            "dry_run": dry_run,
        }
        if dry_run:
            return result
        plugin.put_file(path, fp)
        return {**result, "applied": True}

    def rename_file(
        self,
        plugin_id: str,
        *,
        path: str,
        new_name: str,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "rename_file"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose rename_file().")
        result = {
            "plugin_id": plugin_id,
            "path": path,
            "new_name": new_name,
            "changed": True,
            "dry_run": dry_run,
        }
        if dry_run:
            return result
        plugin.rename_file(path, new_name)
        return {**result, "applied": True}

    def move_file(
        self,
        plugin_id: str,
        *,
        path: str,
        new_path: str,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "move_file"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose move_file().")
        result = {
            "plugin_id": plugin_id,
            "path": path,
            "new_path": new_path,
            "changed": True,
            "dry_run": dry_run,
        }
        if dry_run:
            return result
        plugin.move_file(path, new_path)
        return {**result, "applied": True}

    def set_code_env(
        self,
        plugin_id: str,
        code_env_name: str,
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        settings = self._settings_object(plugin, "get_settings", plugin_id)
        if not hasattr(settings, "set_code_env"):
            raise ValidationError(f"Plugin '{plugin_id}' settings do not expose set_code_env().")

        result = {
            "plugin_id": plugin_id,
            "code_env": code_env_name,
            "changed": True,
            "dry_run": dry_run,
        }
        if dry_run:
            return result
        settings.set_code_env(code_env_name)
        settings.save()
        return {**result, "applied": True}

    def create_code_env(
        self,
        plugin_id: str,
        *,
        python_interpreter: str | None = None,
        conda: bool = False,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "create_code_env"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose create_code_env().")
        result = {
            "plugin_id": plugin_id,
            "python_interpreter": python_interpreter,
            "conda": conda,
            "wait": wait,
            "changed": True,
            "dry_run": dry_run,
        }
        if dry_run:
            return result

        future = plugin.create_code_env(python_interpreter=python_interpreter, conda=conda)
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def update_code_env(
        self,
        plugin_id: str,
        *,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "update_code_env"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose update_code_env().")
        result = {
            "plugin_id": plugin_id,
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
        }
        if dry_run:
            return result

        future = plugin.update_code_env()
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def update_from_store(
        self,
        plugin_id: str,
        *,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "update_from_store"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose update_from_store().")
        result = {
            "plugin_id": plugin_id,
            "source": "store",
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
        }
        if dry_run:
            return result

        future = plugin.update_from_store()
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def update_from_git(
        self,
        plugin_id: str,
        *,
        repository_url: str,
        checkout: str = "master",
        subpath: str | None = None,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "update_from_git"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose update_from_git().")
        if not repository_url:
            raise ValidationError("repository_url is required for plugin updates from git.")

        result = {
            "plugin_id": plugin_id,
            "repository_url": repository_url,
            "checkout": checkout,
            "subpath": subpath,
            "source": "git",
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
        }
        if dry_run:
            return result

        future = plugin.update_from_git(repository_url, checkout=checkout, subpath=subpath)
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def update_from_zip(
        self,
        plugin_id: str,
        *,
        fp: Any,
        wait: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        plugin = self._require_plugin(plugin_id)
        if not hasattr(plugin, "update_from_zip"):
            raise ValidationError(f"Plugin '{plugin_id}' does not expose update_from_zip().")
        if fp is None:
            raise ValidationError("An archive file-like object is required for update_from_zip.")

        result = {
            "plugin_id": plugin_id,
            "changed": True,
            "dry_run": dry_run,
            "wait": wait,
        }
        if dry_run:
            return result
        future = plugin.update_from_zip(fp)
        wait_result = self._wait_for_future(future) if wait else None
        return {
            **result,
            "applied": True,
            "future": self._future_summary(future),
            "wait_result": wait_result,
        }

    def _settings_object(self, plugin: Any, method: str, plugin_id: str) -> Any:
        settings = getattr(plugin, method)()
        if not hasattr(settings, "get_raw"):
            raise ValidationError(f"Plugin '{plugin_id}' settings do not expose get_raw().")
        return settings

    def _safe_get_raw(self, plugin: Any, method_name: str, plugin_id: str) -> dict[str, Any] | list[Any]:
        settings = self._settings_object(plugin, method_name, plugin_id)
        return settings.get_raw()

    @staticmethod
    def _as_usages_data(usages: Any) -> dict[str, Any] | list[Any]:
        if hasattr(usages, "get_raw"):
            return usages.get_raw()
        if isinstance(usages, dict | list):
            return usages
        return {"raw": usages}

    def _normalize_plugin_entry(self, plugin: Any) -> dict[str, Any]:
        if isinstance(plugin, Mapping):
            return dict(plugin)
        return {
            "id": getattr(plugin, "id", None),
            "name": getattr(plugin, "name", None),
        }

    @staticmethod
    def _future_summary(future: Any) -> dict[str, Any]:
        if future is None:
            return {}
        return {
            "id": getattr(future, "id", None) or str(uuid4()),
            "type": type(future).__name__,
        }

    @staticmethod
    def _wait_for_future(future: Any) -> Any:
        if hasattr(future, "wait_for_result"):
            wait_for_result = getattr(future, "wait_for_result")
            if callable(wait_for_result):
                return wait_for_result()
        result = getattr(future, "result", None)
        if callable(result):
            return result()
        raise DSSOperationError("Async future does not expose wait_for_result().")

    @staticmethod
    def _result_from_install(result: Any) -> Any:
        if isinstance(result, Mapping):
            return dict(result)
        return {"result": result}

    def _require_plugin(self, plugin_id: str) -> Any:
        if not plugin_id:
            raise ValidationError("plugin_id is required.")
        if not hasattr(self.client, "get_plugin"):
            raise ValidationError("The connected DSS client does not expose get_plugin().")
        return self.client.get_plugin(plugin_id)
