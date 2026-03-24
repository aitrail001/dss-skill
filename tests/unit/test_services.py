from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence
import unittest
from unittest.mock import Mock

from dku_skill.services.agents import AgentsService
from dku_skill.services.libraries import LibrariesService
from dku_skill.services.datasets import DatasetsService
from dku_skill.services.flow import FlowService
from dku_skill.services.connections import ConnectionsService
from dku_skill.services.jobs import JobsService
from dku_skill.services.managed_folders import ManagedFoldersService
from dku_skill.services.projects import ProjectsService
from dku_skill.services.recipes import RecipesService
from dku_skill.services.scenarios import ScenariosService, summarize_run
from dku_skill.services.plugins import PluginsService
from dku_skill.services.tools import ToolsService
from dku_skill.services.webapps import WebappsService
from dku_skill.services.deployments import DeploymentsService
from dku_skill.services.dashboards import DashboardsService
from dku_skill.services.permissions import PermissionsService
from dku_skill.errors import ValidationError


class FakeLibraryFile:
    def __init__(self, path: str, store: dict[str, str]) -> None:
        self.path = path
        self.name = path.split("/")[-1]
        self.children = None
        self._store = store

    def read(self) -> str:
        return self._store[self.path]

    def write(self, data: str) -> None:
        self._store[self.path] = data


class FakeLibraryFolder:
    def __init__(self, path: str, library: "FakeLibrary") -> None:
        self.path = path
        self.name = "/" if path == "/" else path.split("/")[-1]
        self.children = set()
        self._library = library

    def get_folder(self, path: str) -> "FakeLibraryFolder | None":
        full = _join_path(self.path, path)
        return self._library.folders.get(full)

    def add_folder(self, name: str) -> "FakeLibraryFolder":
        full = _join_path(self.path, name)
        folder = self._library.folders.setdefault(full, FakeLibraryFolder(full, self._library))
        return folder

    def add_file(self, name: str) -> FakeLibraryFile:
        full = _join_path(self.path, name)
        self._library.store.setdefault(full, "")
        return FakeLibraryFile(full, self._library.store)


class FakeLibrary:
    def __init__(self, store: dict[str, str]) -> None:
        self.store = store
        self.folders = {"/": FakeLibraryFolder("/", self)}

    def list(self, path: str = "/") -> list[object]:
        items = []
        prefix = path.rstrip("/")
        for file_path in sorted(self.store):
            if file_path.startswith(prefix):
                items.append(FakeLibraryFile(file_path, self.store))
        return items

    def get_file(self, path: str) -> FakeLibraryFile | None:
        if path in self.store:
            return FakeLibraryFile(path, self.store)
        return None

    def get_folder(self, path: str) -> FakeLibraryFolder | None:
        return self.folders.get(path)


class FakeRecipeSettings:
    def __init__(
        self,
        payload: str,
        *,
        tags: list[str] | None = None,
        code_env: str | None = None,
        inputs: list[str] | None = None,
        outputs: list[str] | None = None,
        params: dict[str, object] | None = None,
        json_payload: dict[str, object] | None = None,
        recipe_raw_definition: dict[str, object] | None = None,
    ) -> None:
        self.payload = payload
        self.tags = tags or []
        self.inputs = inputs or []
        self.outputs = outputs or []
        self.params = params or {}
        self.json_payload = json_payload if json_payload is not None else {}
        self.raw_definition = recipe_raw_definition if recipe_raw_definition is not None else {}
        self.raw_data: dict[str, object] = {
            "payload": payload,
            "tags": list(self.tags),
            "inputs": list(self.inputs),
            "outputs": list(self.outputs),
            "params": dict(self.params),
        }
        if code_env is not None:
            self.raw_data["codeEnv"] = code_env
        self.saved = False

    def get_payload(self) -> str:
        return self.payload

    def set_payload(self, payload: str) -> None:
        self.payload = payload
        self.raw_data["payload"] = payload
    
    def get_json_payload(self) -> dict[str, object]:
        return dict(self.json_payload)

    def set_json_payload(self, payload: dict[str, object]) -> None:
        self.json_payload = dict(payload)
        self.raw_data["json_payload"] = dict(payload)

    def set_code_env(self, inherit: bool | None = None, code_env: str | None = None, use_builtin: bool | None = None) -> None:
        if inherit is not None:
            self.raw_data["codeEnv"] = "PROJECT" if inherit else None
        if code_env is not None:
            self.raw_data["codeEnv"] = code_env
        if use_builtin:
            self.raw_data["codeEnv"] = "BUILTIN"

    def get_recipe_raw_definition(self) -> dict[str, object]:
        return dict(self.raw_definition)

    def get_recipe_inputs(self) -> dict[str, object]:
        return {"main": list(self.inputs)}

    def get_recipe_outputs(self) -> dict[str, object]:
        return {"main": list(self.outputs)}

    def get_recipe_params(self) -> dict[str, object]:
        return dict(self.params)

    def has_input(self, dataset: str) -> bool:
        return dataset in self.inputs

    def has_output(self, dataset: str) -> bool:
        return dataset in self.outputs

    def replace_output(self, current_output_ref: str, new_output_ref: str) -> None:
        self.outputs = [new_output_ref if item == current_output_ref else item for item in self.outputs]
        self.raw_data["outputs"] = list(self.outputs)

    def add_input(self, role: str, ref: str, partition_deps: object = None) -> None:
        self.inputs.append(ref)
        self.raw_data["inputs"] = list(self.inputs)

    def add_output(self, output_id: str, append: bool = False, role: str = "main") -> None:
        if not append and output_id in self.outputs:
            return
        self.outputs.append(output_id)
        self.raw_data["outputs"] = list(self.outputs)

    def replace_input(self, old_input: str, new_input: str) -> None:
        self.inputs = [new_input if item == old_input else item for item in self.inputs]
        self.raw_data["inputs"] = list(self.inputs)

    def get_flat_input_refs(self) -> list[str]:
        return list(self.inputs)

    def get_flat_output_refs(self) -> list[str]:
        return list(self.outputs)

    def set_raw(self, raw: dict[str, object]) -> None:
        self.raw_data = raw
        payload = raw.get("payload")
        if isinstance(payload, str):
            self.payload = payload

    def save(self) -> None:
        self.saved = True

    def get_raw(self) -> dict[str, str]:
        return self.raw_data


class FakeManagedFolder:
    def __init__(self, data: dict[str, object] | None = None) -> None:
        self._raw = dict(data or {})
        self.id = str(self._raw.get("id") or self._raw.get("path") or self._raw.get("name") or "")
        self.saved = False

    def get_raw(self) -> dict[str, object]:
        return dict(self._raw)

    def set_raw(self, raw: Mapping[str, object]) -> None:
        self._raw = dict(raw)

    def save(self) -> None:
        self.saved = True


class FakeConnection:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload

    def get_info(self) -> dict[str, object]:
        return dict(self.payload)


class FakeJob:
    def __init__(self, job_id: str, status: dict[str, object] | None = None) -> None:
        self.job_id = job_id
        self._status = status or {"jobId": job_id, "status": "DONE"}

    def get_status(self) -> dict[str, object]:
        return dict(self._status)


class FakeRecipe:
    def __init__(
        self,
        payload: str,
        recipe_name: str = "recipe_1",
        recipe_type: str = "python",
        inputs: list[str] | None = None,
    ) -> None:
        self._recipe_name = recipe_name
        self.type = recipe_type
        self.settings = FakeRecipeSettings(payload, inputs=inputs)
        self.deleted = False
        self.saved = False
        self.metadata: dict[str, object] = {"name": recipe_name}
        self.status_obj = FakeRecipeStatus()
        self.discussions_obj = FakeRecipeDiscussions()
        self.continuous_activity_obj = FakeRecipeContinuousActivity()
        self.moved_zone: object | None = None

    @property
    def name(self) -> str:
        return self._recipe_name

    def rename(self, new_name: str) -> None:
        self._recipe_name = new_name
        self.metadata["name"] = new_name

    def get_metadata(self) -> dict[str, object]:
        return dict(self.metadata)

    def set_metadata(self, metadata: dict[str, object]) -> None:
        self.metadata = dict(metadata)

    def save(self) -> None:
        self.saved = True

    def get_status(self) -> "FakeRecipeStatus":
        return self.status_obj

    def compute_schema_updates(self) -> "FakeRecipeSchemaUpdates":
        return FakeRecipeSchemaUpdates()

    def delete(self) -> None:
        self.deleted = True

    def get_settings(self) -> FakeRecipeSettings:
        return self.settings

    def run(self, job_type: str = "NON_RECURSIVE_FORCED_BUILD", partitions: list[str] | None = None, wait: bool = True, no_fail: bool = False) -> "FakeRecipeRun":
        return FakeRecipeRun(job_type=job_type, partitions=partitions, wait=wait, no_fail=no_fail)

    def get_discussions(self) -> "FakeRecipeDiscussions":
        return self.discussions_obj

    def get_continuous_activity(self) -> "FakeRecipeContinuousActivity":
        return self.continuous_activity_obj

    def move_to_zone(self, zone: object) -> None:
        self.moved_zone = zone


class FakeRecipeRun:
    def __init__(self, *, job_type: str, partitions: list[str] | None, wait: bool, no_fail: bool) -> None:
        self.job_type = job_type
        self.partitions = partitions
        self.wait = wait
        self.no_fail = no_fail
        self.id = "run-1"

    def get_status(self) -> dict[str, str]:
        return {
            "job_type": self.job_type,
            "partitions": self.partitions,
            "wait": self.wait,
            "no_fail": self.no_fail,
            "state": "DONE",
        }


class FakeProjectSettings(Mapping[str, object]):
    def __init__(self) -> None:
        self.store: dict[str, object] = {"description": "project settings"}

    def __getitem__(self, key: str) -> object:
        return self.store[key]

    def __iter__(self):
        return iter(self.store)

    def __len__(self) -> int:
        return len(self.store)


class FakeDSSClientForProjects:
    def __init__(self) -> None:
        self.saved_project: str | None = None
        self.save_payload: dict[str, object] | None = None
        self.connections = [
            {"name": "conn_filesystem", "type": "Filesystem", "id": "conn_filesystem"},
            {"name": "conn_sql", "type": "PostgreSQL", "id": "conn_sql"},
        ]
        self.projects = [
            {"projectKey": "DSS_DEV", "name": "Development"},
            {"projectKey": "DSS_TEST", "name": "Test"},
        ]
        self.project = FakeProjectSettingsContainer()
        self.project.project_key = "DSS_DEV"
        self.project.get_settings = self._get_project_settings  # type: ignore[method-assign]
        self.project.set_settings = self._set_project_settings  # type: ignore[method-assign]
        self.project.save_settings = self._save_project_settings  # type: ignore[method-assign]
        self.project.set_project_name = self._set_project_name  # type: ignore[method-assign]
        self.project.name = "Development"

    def list_projects(self) -> list[dict[str, str]]:
        return self.projects

    def list_connections(self, include_details: bool = True) -> list[dict[str, str]]:
        if include_details:
            return list(self.connections)
        return [{"name": item["name"]} for item in self.connections]

    def get_connection(self, name: str) -> dict[str, str] | FakeConnection:
        for item in self.connections:
            if item.get("name") == name or item.get("id") == name:
                return item
        return {"name": name, "status": "missing"}

    def get_project(self, project_key: str) -> "FakeProjectSettingsContainer":
        if project_key != self.project.project_key:
            raise ValidationError(f"Project '{project_key}' not found.")
        return self.project

    def _get_project_settings(self) -> dict[str, object]:
        return {"description": "project settings", "name": self.project.name}

    def _set_project_settings(self, payload: Mapping[str, object]) -> None:
        self.project.saved_payload = dict(payload)

    def _save_project_settings(self) -> None:
        self.saved_project = self.project.project_key
        self.save_payload = getattr(self.project, "saved_payload", {}).copy() if hasattr(self.project, "saved_payload") else None

    def _set_project_name(self, name: str) -> None:
        self.project.name = name


class FakeProjectSettingsContainer:
    project_key: str
    name: str
    saved_payload: dict[str, object]

    def list_users(self) -> list[dict[str, str]]:
        return [{"id": "u1", "email": "user1@example.com"}, {"id": "u2", "email": "user2@example.com"}]


class FakeRecipeStatus:
    def get_raw(self) -> dict[str, str]:
        return {"status": "READY"}

    def get_selected_engine_details(self) -> dict[str, str]:
        return {"type": "SPARK"}

    def get_engines_details(self) -> list[dict[str, str]]:
        return [{"type": "SPARK"}, {"type": "RAY"}]

    def get_status_severity(self) -> str:
        return "SUCCESS"

    def get_status_messages(self, as_objects: bool = False) -> list[dict[str, str]] | list[object]:
        messages = [{"severity": "INFO", "code": "OK", "title": "No issues", "message": "All good", "details": ""}]
        return messages


class FakeRecipeDiscussions:
    def get_raw(self) -> dict[str, str]:
        return {"comments": []}


class FakeRecipeContinuousActivity:
    def get_raw(self) -> dict[str, str]:
        return {"active": False}


@dataclass
class FakeRecipeListItem:
    name: str
    recipe_type: str = "python"
    tags: list[str] | None = None
    project_key: str = "DSS_DEV"
    id: str | None = None

    def to_recipe(self) -> FakeRecipe:
        return FakeRecipe("print('old')\n", recipe_name=self.name, recipe_type=self.recipe_type)

    def __post_init__(self) -> None:
        if self.id is None:
            self.id = self.name


@dataclass
class FakeRecipeSchemaUpdates:
    action_required: bool = True
    applied: bool = False

    def any_action_required(self) -> bool:
        return self.action_required

    def get_raw(self) -> dict[str, bool]:
        return {"any_action_required": self.action_required}

    def apply(self) -> None:
        self.applied = True


class FakeWebappSettings:
    def __init__(self, data: dict[str, object]) -> None:
        self.data = data
        self.saved = False

    def get_raw(self) -> dict[str, object]:
        return self.data

    def save(self) -> None:
        self.saved = True


class FakeWebappState:
    def __init__(self, running: bool = True) -> None:
        self.state = {"projectKey": "DSS_DEV", "webAppId": "webapp_1", "futureInfo": {"alive": True}}
        self.running = running


class FakeFuture:
    def __init__(self, name: str) -> None:
        self.name = name
        self.wait_for_result_called = False
        self.result = {"operation": name}

    def wait_for_result(self) -> dict[str, str]:
        self.wait_for_result_called = True
        return self.result


class FakePluginSettings:
    def __init__(self, raw: dict[str, Any] | None = None) -> None:
        self.raw = dict(raw or {})
        self.saved = False

    def get_raw(self) -> dict[str, Any]:
        return dict(self.raw)

    def set_code_env(self, code_env: str) -> None:
        self.raw["codeEnv"] = code_env

    def save(self) -> None:
        self.saved = True


class FakePlugin:
    def __init__(self, plugin_id: str = "plugin_1", *, name: str | None = None) -> None:
        self.id = plugin_id
        self.name = name or plugin_id
        self.settings = FakePluginSettings({"id": plugin_id, "name": self.name})
        self.project_settings: dict[str, FakePluginSettings] = {}
        self.files: dict[str, str] = {"/plugin.py": "def run(): pass"}
        self.list_usages_calls: list[str | None] = []
        self.delete_called: dict[str, bool] = {"called": False}
        self.put_file_calls: list[tuple[str, Any]] = []
        self.rename_file_calls: list[tuple[str, str]] = []
        self.move_file_calls: list[tuple[str, str]] = []

    def list_usages(self, project_key: str | None = None) -> list[dict[str, str]]:
        self.list_usages_calls.append(project_key)
        return [{"project": project_key or "global", "pluginId": self.id}]

    def list_files(self) -> list[str]:
        return list(self.files.keys())

    def get_file(self, path: str) -> io.StringIO:
        if path not in self.files:
            raise FileNotFoundError(path)
        return io.StringIO(self.files[path])

    def get_settings(self) -> FakePluginSettings:
        return self.settings

    def get_project_settings(self, project_key: str | None = None) -> FakePluginSettings:
        key = project_key or "default"
        if key not in self.project_settings:
            self.project_settings[key] = FakePluginSettings({"project": key})
        return self.project_settings[key]

    def delete(self, force: bool = False) -> FakeFuture:
        self.delete_called = {"called": True, "force": force}
        return FakeFuture("delete")

    def put_file(self, path: str, fp: Any) -> None:
        content = fp.read()
        if not isinstance(content, str):
            content = content.decode("utf-8")
        self.put_file_calls.append((path, content))
        self.files[path] = content

    def rename_file(self, path: str, new_name: str) -> None:
        self.rename_file_calls.append((path, new_name))

    def move_file(self, path: str, new_path: str) -> None:
        self.move_file_calls.append((path, new_path))

    def create_code_env(self, python_interpreter: str | None = None, conda: bool = False) -> FakeFuture:
        return FakeFuture("create_code_env")

    def update_code_env(self) -> FakeFuture:
        return FakeFuture("update_code_env")

    def update_from_store(self) -> FakeFuture:
        return FakeFuture("update_from_store")

    def update_from_git(
        self,
        repository_url: str,
        checkout: str,
        subpath: str | None = None,
    ) -> FakeFuture:
        return FakeFuture("update_from_git")

    def update_from_zip(self, fp: Any) -> FakeFuture:
        _ = fp.read()
        return FakeFuture("update_from_zip")


class FakeDSSClientForPlugins:
    def __init__(self) -> None:
        self.plugin = FakePlugin("plugin_1")
        self.plugins: dict[str, FakePlugin] = {"plugin_1": self.plugin}
        self.installs: list[str] = []
        self.archive_installs: list[str] = []

    def list_plugins(self) -> list[Any]:
        return [self.plugin, {"id": "dict_plugin", "name": "Dict Plugin"}]

    def get_plugin(self, plugin_id: str) -> FakePlugin:
        return self.plugins[plugin_id]

    def install_plugin_from_store(self, plugin_id: str) -> FakeFuture:
        self.installs.append(plugin_id)
        return FakeFuture("install_from_store")

    def install_plugin_from_git(
        self,
        repository_url: str,
        checkout: str = "master",
        subpath: str | None = None,
    ) -> FakeFuture:
        self.installs.append(f"git:{repository_url}:{checkout}:{subpath}")
        return FakeFuture("install_from_git")

    def start_install_plugin_from_archive(self, fp: Any) -> FakeFuture:
        _ = fp.read()
        self.archive_installs.append("started")
        return FakeFuture("install_from_archive")

    def install_plugin_from_archive(self, fp: Any) -> FakeFuture:
        _ = fp.read()
        self.archive_installs.append("direct")
        return FakeFuture("install_from_archive")


class FakeWebappBackendSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, int | None, object | None]] = []

    def _record(
        self,
        method: str,
        path: str,
        *,
        timeout: int | None = None,
        payload: object | None = None,
    ) -> "_FakeWebappBackendResponse":
        self.calls.append((method, path, timeout, payload))
        return _FakeWebappBackendResponse(status_code=200, ok=True, text="ok")

    def get(self, path: str, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        return self._record("GET", path, timeout=timeout)

    def head(self, path: str, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        return self._record("HEAD", path, timeout=timeout)

    def post(self, path: str, json: object | None = None, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        return self._record("POST", path, timeout=timeout, payload=json)

    def put(self, path: str, json: object | None = None, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        return self._record("PUT", path, timeout=timeout, payload=json)

    def patch(self, path: str, json: object | None = None, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        return self._record("PATCH", path, timeout=timeout, payload=json)

    def delete(self, path: str, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        return self._record("DELETE", path, timeout=timeout)

    def options(self, path: str, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        return self._record("OPTIONS", path, timeout=timeout)


@dataclass
class _FakeWebappBackendResponse:
    status_code: int
    ok: bool
    text: str


class FakeWebappBackend:
    def __init__(self, base_url: str = "http://dss/webapp") -> None:
        self.base_url = base_url
        self.session = FakeWebappBackendSession()

    def url_for_path(self, path: str) -> str:
        if path.startswith("/"):
            return f"{self.base_url}{path}"
        return f"{self.base_url}/{path}"


class FakeWebapp:
    def __init__(self, data: dict[str, object]) -> None:
        self.settings = FakeWebappSettings(data)
        self.backend = FakeWebappBackend()
        self.restart_calls = 0
        self.stop_calls = 0
        self.last_restart_waited: bool | None = None
        self.last_stop_waited: bool | None = None
        self.state = FakeWebappState()
        self.id = data.get("id", "webapp_1")
        self.name = str(data.get("name", "my_webapp"))
        self.project_key = str(data.get("projectKey", "DSS_DEV"))

    def get_settings(self) -> FakeWebappSettings:
        return self.settings

    def get_state(self) -> FakeWebappState:
        return self.state

    def get_backend_client(self) -> FakeWebappBackend:
        return self.backend

    def start_or_restart_backend(self) -> FakeFuture:
        self.restart_calls += 1
        return FakeFuture("start_or_restart_backend")

    def stop_backend(self) -> FakeFuture:
        self.stop_calls += 1
        return FakeFuture("stop_backend")


@dataclass
class FakeWebappListItem:
    id: str
    name: str
    project_key: str = "DSS_DEV"


class FakeLegacyWebappListItem:
    def __init__(self, webapp_id: str, name: str, project_key: str) -> None:
        self.id = webapp_id
        self.name = name
        self.project_key = project_key

    def to_webapp(self) -> FakeWebapp:
        return FakeWebapp({
            "id": self.id,
            "name": self.name,
            "projectKey": self.project_key,
        })


class _FakeWebappCreateResponse:
    def __init__(self, supports_post: bool) -> None:
        self.headers = {"Allow": "GET,HEAD,PUT,POST,OPTIONS" if supports_post else "GET,HEAD,OPTIONS"}


class FakeWebappCreateClient:
    def __init__(self, supports_post: bool = False) -> None:
        self.supports_post = supports_post
        self.post_body = None

    def _perform_http(self, method: str, _path: str, **_kwargs) -> _FakeWebappCreateResponse:
        if method == "OPTIONS":
            return _FakeWebappCreateResponse(self.supports_post)
        raise AssertionError(f"Unexpected HTTP method for unit test client: {method}")

    def _perform_json(self, method: str, _path: str, body=None, **_kwargs) -> dict[str, str]:
        if method == "POST":
            self.post_body = body
            return {"id": "webapp-created"}
        raise AssertionError(f"Unexpected JSON method for unit test client: {method}")


class FakeCompletionResponse:
    success = True
    text = "pong"
    tool_calls = None
    tool_validation_requests = None
    memory_fragment = None


class FakeCompletion:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []
        self.memory_fragment: dict[str, Any] | None = None
        self.tool_validation_requests: list[dict[str, Any]] | None = None
        self.tool_validation_responses: list[dict[str, Any]] = []

    def with_message(self, message: str, role: str = "user") -> "FakeCompletion":
        self.messages.append((role, message))
        return self

    def with_memory_fragment(self, memory_fragment: dict[str, Any]) -> "FakeCompletion":
        self.memory_fragment = memory_fragment
        return self

    def with_tool_calls(self, tool_calls: list[dict[str, Any]]) -> "FakeCompletion":
        self.tool_calls = list(tool_calls)
        return self

    def with_tool_validation_requests(self, requests: list[dict[str, Any]]) -> "FakeCompletion":
        self.tool_validation_requests = requests
        return self

    def with_tool_validation_response(
        self,
        validation_request_id: str,
        validated: bool,
        arguments: str | None = None,
    ) -> "FakeCompletion":
        self.tool_validation_responses.append(
            {
                "validation_request_id": validation_request_id,
                "validated": validated,
                "arguments": arguments,
            }
        )
        return self

    def execute(self) -> FakeCompletionResponse:
        return FakeCompletionResponse()


class FakeAgentVersionSettings:
    def __init__(self, version_id: str, llm_id: str = "llm-default", tools: list[object] | None = None) -> None:
        self.version_id = version_id
        self.llm_id = llm_id
        self.tools = tools or []
        self.saved = False

    def add_tool(self, tool: object) -> None:
        self.tools.append(tool)


class FakeAgentSettings:
    def __init__(
        self,
        *,
        active_version: str = "v1",
        versions: list[str] | None = None,
        llm_id: str = "llm-default",
    ) -> None:
        self.version_ids = versions or ["v1", "v2"]
        self.active_version = active_version
        self._version_payloads: dict[str, FakeAgentVersionSettings] = {
            version_id: FakeAgentVersionSettings(version_id, llm_id=llm_id, tools=[{"toolRef": "tool_1"}])
            for version_id in self.version_ids
        }
        self.saved = False

    def get_version_ids(self) -> list[str]:
        return list(self.version_ids)

    def get_version_settings(self, version_id: str) -> FakeAgentVersionSettings:
        return self._version_payloads[version_id]

    def get_raw(self) -> dict[str, object]:
        return {"activeVersion": self.active_version}

    def save(self) -> None:
        self.saved = True


class FakeLLM:
    def __init__(self) -> None:
        self.completion = FakeCompletion()

    def new_completion(self) -> FakeCompletion:
        return self.completion


class FakeAgent:
    def __init__(self, agent_id: str = "agent_1") -> None:
        self.id = agent_id
        self.llm = FakeLLM()
        self._settings = FakeAgentSettings()
        self.last_status: dict[str, Any] | None = None
        self.last_wake_up: dict[str, Any] | None = None
        self.last_shutdown: dict[str, Any] | None = None
        self.last_deleted = False

    def as_llm(self) -> FakeLLM:
        return self.llm

    def get_settings(self) -> FakeAgentSettings:
        return self._settings

    def status(self, version_id: str | None = None) -> dict[str, Any]:
        self.last_status = {"version_id": version_id}
        return {"agent": self.id, "version_id": version_id, "status": "READY"}

    def wake_up(self, version_id: str | None = None) -> str:
        self.last_wake_up = {"version_id": version_id}
        return f"{self.id}:wake-up"

    def shutdown(self, version_id: str | None = None, force: bool = False) -> str:
        self.last_shutdown = {"version_id": version_id, "force": force}
        return f"{self.id}:shutdown:{force}"

    def delete(self) -> str:
        self.last_deleted = True
        return f"{self.id}:deleted"


@dataclass
class FakeCreatedAgent:
    id: str = "created_agent"


class FakeDatasetSettings:
    def __init__(self, payload: dict[str, Any] | None = None) -> None:
        self._payload = payload or {}
        self.saved = False

    def get_raw(self) -> dict[str, Any]:
        return dict(self._payload)

    def set_raw(self, payload: dict[str, Any]) -> None:
        self._payload = dict(payload)

    def get_schema(self) -> dict[str, Any]:
        return dict(self._payload.get("schema", {}))

    def set_schema(self, schema: Mapping[str, Any]) -> None:
        self._payload["schema"] = dict(schema)

    def get_metadata(self) -> dict[str, Any]:
        return dict(self._payload.get("metadata", {}))

    def set_metadata(self, metadata: Mapping[str, Any]) -> None:
        self._payload["metadata"] = dict(metadata)

    def save(self) -> None:
        self.saved = True


class FakeDatasetBuildRun:
    def __init__(self, dataset: str, *, job_type: str, partitions: list[str] | None, wait: bool, no_fail: bool) -> None:
        self.dataset = dataset
        self.job_type = job_type
        self.partitions = partitions
        self.wait = wait
        self.no_fail = no_fail

    def get_info(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset,
            "jobType": self.job_type,
            "partitions": self.partitions,
            "wait": self.wait,
            "noFail": self.no_fail,
        }


class FakeDataset:
    def __init__(self, name: str = "dataset_1") -> None:
        self.name = name
        self.partitions = ["all", "p1", "p2"]
        self.settings = FakeDatasetSettings(
            {
                "name": name,
                "schema": {"fields": []},
                "metadata": {"description": "sample"},
                "definition": {"type": "Filesystem"},
            }
        )
        self.definition: dict[str, Any] = {"type": "Filesystem"}
        self.save_calls = 0
        self.copy_calls: list[tuple[str, bool, str]] = []
        self.clear_calls: list[list[str] | None] = []
        self.upload_calls: list[str] = []

    def get_settings(self) -> FakeDatasetSettings:
        return self.settings

    def get_definition(self) -> dict[str, Any]:
        return dict(self.definition)

    def set_definition(self, definition: dict[str, Any]) -> None:
        self.definition = dict(definition)

    def save(self) -> None:
        self.save_calls += 1

    def build(self, job_type: str, partitions: list[str] | None = None, wait: bool = True, no_fail: bool = False) -> FakeDatasetBuildRun:
        return FakeDatasetBuildRun(self.name, job_type=job_type, partitions=partitions, wait=wait, no_fail=no_fail)

    def copy_to(self, target: str, sync_schema: bool = True, write_mode: str = "OVERWRITE") -> dict[str, Any]:
        self.copy_calls.append((target, sync_schema, write_mode))
        return {"target": target, "sync_schema": sync_schema, "write_mode": write_mode}

    def get_partitions(self) -> list[str]:
        return list(self.partitions)

    def delete_dataset_partition(self, partition: str) -> None:
        if partition in self.partitions:
            self.partitions = [item for item in self.partitions if item != partition]

    def get_outbound_connections(self) -> list[dict[str, str]]:
        return [
            {"id": f"{self.name}-out", "type": "flow", "target": "raw_export"},
            {"id": f"{self.name}-out-2", "type": "flow", "target": "features"},
        ]

    def clear(self, partitions: list[str] | None = None) -> dict[str, Any]:
        self.clear_calls.append(partitions)
        return {"cleared": True, "partitions": partitions}

    def uploaded_add_file(self, fp: Any, filename: str) -> dict[str, Any]:
        self.upload_calls.append(filename)
        payload = fp.read() if hasattr(fp, "read") else fp
        if hasattr(fp, "read"):
            fp.seek(0)
        return {"filename": filename, "size": len(payload or b"")}

    def delete(self, drop_data: bool = False) -> str:
        return f"deleted:{self.name}:{drop_data}"


class FakeScenarioRun:
    def __init__(
        self,
        project_key: str = "DSS_DEV",
        scenario_id: str = "scenario_1",
        run_id: str = "run_1",
        outcome: str = "SUCCEEDED",
    ) -> None:
        self.run_id = run_id
        self.info = {
            "scenario": {"projectKey": project_key, "id": scenario_id},
            "runId": run_id,
            "result": {"outcome": outcome},
            "start": 100,
            "end": 105,
        }
        self.details = {"stepRuns": []}

    def get_info(self) -> dict[str, Any]:
        return dict(self.info)

    def get_details(self) -> dict[str, Any]:
        return dict(self.details)


class FakeScenarioSettings:
    def __init__(self) -> None:
        self.raw: dict[str, Any] = {"name": "scenario_1"}
        self.saved = False

    def get_raw(self) -> dict[str, Any]:
        return dict(self.raw)

    def save(self) -> None:
        self.saved = True


class FakeScenario:
    def __init__(self, scenario_id: str = "scenario_1") -> None:
        self.id = scenario_id
        self._settings = FakeScenarioSettings()
        self.last_runs = [
            FakeScenarioRun("DSS_DEV", scenario_id, "run_recent_2"),
            FakeScenarioRun("DSS_DEV", scenario_id, "run_recent_1", outcome="FAILED"),
        ]

    def get_settings(self) -> FakeScenarioSettings:
        return self._settings

    def get_status(self) -> dict[str, str]:
        return {"state": "READY"}

    def run(self, params: dict[str, Any] | None = None) -> FakeScenarioRun:
        return FakeScenarioRun("DSS_DEV", self.id, "run_now")

    def run_and_wait(self, params: dict[str, Any] | None = None, no_fail: bool = False) -> FakeScenarioRun:
        return FakeScenarioRun("DSS_DEV", self.id, "run_wait")

    def get_last_runs(self, limit: int = 10, only_finished_runs: bool = False) -> list[FakeScenarioRun]:
        return self.last_runs[:limit]

    def get_last_finished_run(self) -> FakeScenarioRun:
        return self.last_runs[0]

    def get_last_successful_run(self) -> FakeScenarioRun:
        return self.last_runs[0]

    def get_current_run(self) -> FakeScenarioRun:
        return FakeScenarioRun("DSS_DEV", self.id, "run_current", outcome="RUNNING")

    def get_run(self, run_id: str) -> FakeScenarioRun:
        return FakeScenarioRun("DSS_DEV", self.id, run_id)

    def get_average_duration(self, limit: int = 3) -> float:
        return 12.3 * limit


@dataclass
class FakeScenarioListItem:
    id: str
    name: str


class FakeTool:
    def __init__(self, tool_id: str = "tool_1", tool_type: str = "TYPE", name: str = "my_tool") -> None:
        self.id = tool_id
        self.type = tool_type
        self.name = name
        self._settings = FakeWebappSettings({"payload": "tool"})
        self._descriptor = {"type": tool_type}
        self.last_run: dict[str, Any] | None = None
        self.last_langchain_context: dict[str, Any] | None = None
        self.last_tool_call: dict[str, Any] | None = None
        self.last_deleted = False

    def get_settings(self) -> FakeWebappSettings:
        return self._settings

    def get_descriptor(self) -> dict[str, str]:
        return self._descriptor

    def run(
        self,
        input_text: str,
        context: dict[str, Any] | None = None,
        subtool_name: str | None = None,
        memory_fragment: dict[str, Any] | None = None,
        tool_validation_requests: Sequence[dict[str, Any]] | None = None,
        tool_validation_responses: Sequence[dict[str, Any]] | None = None,
    ) -> dict[str, str]:
        self.last_run = {
            "input_text": input_text,
            "context": context,
            "subtool_name": subtool_name,
            "memory_fragment": memory_fragment,
            "tool_validation_requests": tool_validation_requests,
            "tool_validation_responses": tool_validation_responses,
        }
        return {"ok": True, "run": self.last_run}

    def delete(self) -> str:
        self.last_deleted = True
        return f"{self.id}:deleted"

    def as_langchain_structured_tool(self, context: dict[str, Any] | None = None) -> dict[str, Any]:
        self.last_langchain_context = context
        return {"tool_id": self.id, "context": context, "mode": "structured"}

    def describe_tool_call(
        self,
        input_text: str,
        descriptor: dict[str, Any],
        context: dict[str, Any] | None = None,
        subtool_name: str | None = None,
    ) -> str:
        self.last_tool_call = {
            "input_text": input_text,
            "descriptor": descriptor,
            "context": context,
            "subtool_name": subtool_name,
        }
        return "described"


class FakeDeployment:
    def __init__(self, app_id: str, *, name: str | None = None, status: str = "STOPPED") -> None:
        self.id = app_id
        self.name = name or app_id
        self.status = status
        self.status_updates: list[str] = []

    def get_status(self) -> dict[str, str]:
        return {"id": self.id, "status": self.status}


class FakeDashboard:
    def __init__(self, dashboard_id: str, *, name: str = "dashboard") -> None:
        self.id = dashboard_id
        self.name = name
        self.tags: list[str] = []

    def get_raw(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "tags": list(self.tags)}

    def set_raw(self, payload: Mapping[str, Any]) -> None:
        self.tags = list(payload.get("tags", self.tags))


class FakePermission:
    def __init__(self, perm_id: str, *, raw: dict[str, Any] | None = None) -> None:
        self.id = perm_id
        self.raw = dict(raw or {"id": perm_id, "name": perm_id})
        self.saved = False

    def get_raw(self) -> dict[str, Any]:
        return dict(self.raw)

    def set_raw(self, payload: Mapping[str, Any]) -> None:
        self.raw.clear()
        self.raw.update(dict(payload))

    def save(self) -> None:
        self.saved = True


@dataclass
class FakeProject:
    project_key: str = "DSS_DEV"
    client: object = field(default_factory=FakeWebappCreateClient)

    def __post_init__(self) -> None:
        self.library = FakeLibrary({"/lib/sample.py": "print('old')\n"})
        self.recipe = FakeRecipe("print('old')\n")
        self.webapp = FakeWebapp({"params": {"code": "old"}})
        self.agent = FakeAgent()
        self.datasets: dict[str, FakeDataset] = {"dataset_1": FakeDataset("dataset_1")}
        self.managed_folders: dict[str, FakeManagedFolder] = {
            "/mf/raw": FakeManagedFolder(
                {"id": "/mf/raw", "name": "raw", "description": "raw input"}
            ),
        }
        self.scenario = FakeScenario("scenario_1")
        self._jobs = {
            "job_1": FakeJob("job_1", {"jobId": "job_1", "status": "DONE", "projectKey": self.project_key}),
        }
        self._tools = {
            "tool_1": FakeTool(tool_id="tool_1"),
            "tool_2": FakeTool(tool_id="tool_2", name="shared"),
        }
        self._deployments = {
            "app_1": FakeDeployment("app_1", name="api-service", status="STOPPED"),
        }
        self._dashboards = {
            "dash_1": FakeDashboard("dash_1", name="finance-dashboard"),
        }
        self._permissions = {
            "perm_1": FakePermission(
                "perm_1",
                raw={"id": "perm_1", "name": "read-only", "type": "PROJECT", "raw": {"mode": "read"}},
            )
        }
        self._llms = [
            {"id": "llm-azure", "type": "AZURE_OPENAI", "description": "Azure OpenAI"},
            {"id": "agent:llm-local", "type": "LOCAL", "description": "Local"},
        ]

    def get_library(self) -> FakeLibrary:
        return self.library

    def get_recipe(self, recipe_name: str) -> FakeRecipe:
        return self.recipe

    def list_recipes(self, as_type: str = "listitems") -> list[object]:
        if as_type == "objects":
            return [self.recipe]
        return [FakeRecipeListItem(name=self.recipe.name, recipe_type=self.recipe.type)]

    def get_webapp(self, webapp_id: str) -> FakeWebapp:
        return self.webapp

    def get_agent(self, agent_id: str) -> FakeAgent:
        return self.agent

    def create_agent(self, name: str, agent_type: str, *, plugin_agent_type: str | None = None) -> FakeCreatedAgent:
        return FakeCreatedAgent(id=f"{name}_{agent_type}")

    def list_llms(self, purpose: str | None = None) -> list[dict[str, str]]:
        if purpose:
            return [item for item in self._llms if isinstance(item, dict) and purpose in str(item.get("id"))]
        return self._llms

    def get_agent_tool(self, tool_id: str) -> FakeTool:
        if tool_id not in self._tools:
            self._tools[tool_id] = FakeTool(tool_id=tool_id)
        return self._tools[tool_id]

    def list_deployments(self) -> list[FakeDeployment]:
        return list(self._deployments.values())

    def get_deployment(self, application_id: str) -> FakeDeployment:
        return self._deployments[application_id]

    def set_deployment_status(self, application_id: str, status: str) -> None:
        deployment = self.get_deployment(application_id)
        deployment.status = status
        deployment.status_updates.append(status)

    def list_dashboards(self, as_type: str = "listitems") -> list[FakeDashboard]:
        if as_type == "objects":
            return list(self._dashboards.values())
        return [
            {
                "id": item.id,
                "name": item.name,
                "projectKey": self.project_key,
            }
            for item in self._dashboards.values()
        ]

    def get_dashboard(self, dashboard_id: str) -> FakeDashboard:
        return self._dashboards[dashboard_id]

    def set_dashboard_tags(self, dashboard_id: str, tags: list[str]) -> None:
        dashboard = self.get_dashboard(dashboard_id)
        dashboard.set_raw({"tags": tags})

    def list_permissions(self) -> list[FakePermission]:
        return list(self._permissions.values())

    def get_permission(self, permission_id: str) -> FakePermission:
        return self._permissions[permission_id]

    def set_permission(self, permission_id: str, payload: Mapping[str, Any]) -> None:
        permission = self.get_permission(permission_id)
        permission.set_raw(payload)
        permission.save()

    def list_agent_tools(self, include_shared: bool = False) -> list[FakeTool]:
        return list(self._tools.values())

    def new_agent_tool(self, tool_type: str, name: str | None = None, id: str | None = None) -> FakeTool:
        tool = FakeTool(tool_id=id or "new_tool", tool_type=tool_type, name=name or tool_type)
        self._tools[tool.id] = tool
        return tool

    def create_agent_tool(self, *args, **kwargs) -> FakeTool:
        return FakeTool(tool_id="tool_created", tool_type=args[0] if args else "TYPE")

    def list_webapps(self, as_type: str = "listitems") -> list[FakeWebappListItem]:
        return [FakeWebappListItem("webapp_1", "my_webapp")]

    def list_agents(self) -> list[FakeAgent]:
        return [FakeAgent("agent_1")]

    def list_datasets(self, as_type: str = "listitems") -> list[object]:
        datasets = list(self.datasets.values())
        if as_type == "objects":
            return datasets
        return [
            {
                "id": d.name,
                "name": d.name,
                "projectKey": self.project_key,
                "type": "dataset",
            }
            for d in datasets
        ]

    def get_dataset(self, dataset_name: str) -> FakeDataset:
        if dataset_name not in self.datasets:
            raise ValidationError(f"Dataset '{dataset_name}' not found.")
        return self.datasets[dataset_name]

    def delete_dataset_partition(self, dataset_name: str, partition: str) -> None:
        dataset = self.get_dataset(dataset_name)
        dataset.delete_dataset_partition(partition)

    def list_managed_folders(self, as_type: str = "listitems") -> list[object]:
        folders = list(self.managed_folders.values())
        if as_type == "objects":
            return folders
        return [{"id": folder._raw.get("id"), "name": folder._raw.get("name")} for folder in folders]

    def get_managed_folder(self, path: str) -> FakeManagedFolder:
        if path not in self.managed_folders:
            self.managed_folders[path] = FakeManagedFolder({"id": path, "name": path})
        return self.managed_folders[path]

    def list_jobs(self) -> list[FakeJob]:
        return list(self._jobs.values())

    def get_job(self, job_id: str) -> FakeJob:
        if job_id not in self._jobs:
            raise ValidationError(f"Job '{job_id}' not found.")
        return self._jobs[job_id]

    def create_dataset(self, name: str, type: str = "filesystem", params: Mapping[str, Any] | None = None, formatType: str | None = None, formatParams: Mapping[str, Any] | None = None) -> FakeDataset:
        dataset = FakeDataset(name)
        self.datasets[name] = dataset
        return dataset

    def create_upload_dataset(self, name: str, connection: str | None = None) -> FakeDataset:
        return self.create_dataset(name)

    def create_filesystem_dataset(self, name: str, connection: str, path_in_connection: str) -> FakeDataset:
        return self.create_dataset(name)

    def create_fslike_dataset(
        self,
        name: str,
        dataset_type: str,
        connection: str,
        path_in_connection: str,
        extra_params: Mapping[str, Any] | None = None,
    ) -> FakeDataset:
        return self.create_dataset(name)

    def create_sql_table_dataset(
        self,
        name: str,
        dataset_type: str,
        connection: str,
        table: str,
        schema: str,
        catalog: str | None = None,
    ) -> FakeDataset:
        return self.create_dataset(name)

    def create_s3_dataset(
        self,
        name: str,
        connection: str,
        path_in_connection: str,
        bucket: str | None = None,
    ) -> FakeDataset:
        return self.create_dataset(name)

    def create_gcs_dataset(
        self,
        name: str,
        connection: str,
        path_in_connection: str,
        bucket: str | None = None,
    ) -> FakeDataset:
        return self.create_dataset(name)

    def create_azure_blob_dataset(
        self,
        name: str,
        connection: str,
        path_in_connection: str,
        container: str | None = None,
    ) -> FakeDataset:
        return self.create_dataset(name)

    def create_scenario(self, scenario_name: str, type: str, definition: Mapping[str, Any] | None = None) -> FakeScenario:
        self.scenario = FakeScenario(scenario_name)
        return self.scenario

    def list_scenarios(self, as_type: str = "listitems") -> list[object]:
        if as_type == "objects":
            return [self.scenario]
        return [FakeScenarioListItem(id="scenario_1", name="scenario_1")]

    def get_scenario(self, scenario_id: str) -> FakeScenario:
        return self.scenario

class ServicesTests(unittest.TestCase):
    def test_projects_list_returns_known_items(self) -> None:
        client = FakeDSSClientForProjects()
        service = ProjectsService(client)
        result = service.list()
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["projects"][0]["project_key"], "DSS_DEV")

    def test_projects_get_and_members_require_explicit_project_key(self) -> None:
        client = FakeDSSClientForProjects()
        service = ProjectsService(client)
        details = service.get("DSS_DEV")
        self.assertEqual(details["project_key"], "DSS_DEV")
        members = service.members("DSS_DEV")
        self.assertEqual(members["member_count"], 2)

    def test_projects_settings_patch_dry_run_does_not_apply(self) -> None:
        client = FakeDSSClientForProjects()
        service = ProjectsService(client)
        result = service.patch_settings("DSS_DEV", {"description": "updated"}, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(result.get("applied", False))
        self.assertIsNone(client.saved_project)

    def test_projects_settings_patch_apply_saves(self) -> None:
        client = FakeDSSClientForProjects()
        service = ProjectsService(client)
        result = service.patch_settings("DSS_DEV", {"description": "updated"}, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(client.saved_project, "DSS_DEV")

    def test_connections_list_get(self) -> None:
        client = FakeDSSClientForProjects()
        service = ConnectionsService(client)
        listed = service.list()
        self.assertEqual(listed["count"], 2)
        self.assertEqual(listed["connections"][0]["name"], "conn_filesystem")

        info = service.get("conn_filesystem")
        self.assertEqual(info["connection_name"], "conn_filesystem")

    def test_managed_folders_list_get_patch(self) -> None:
        project = FakeProject()
        service = ManagedFoldersService(project)
        listed = service.list()
        self.assertEqual(len(listed["managed_folders"]), 1)
        self.assertEqual(listed["managed_folders"][0]["id"], "/mf/raw")

        details = service.get("/mf/raw")
        self.assertEqual(details["folder_path"], "/mf/raw")

        dry = service.patch("/mf/raw", {"description": "changed"}, dry_run=True)
        self.assertTrue(dry["dry_run"])

        applied = service.patch("/mf/raw", {"description": "changed"}, dry_run=False)
        self.assertTrue(applied["changed"])
        self.assertTrue(applied["applied"])

    def test_flow_partition_and_links_coverage(self) -> None:
        project = FakeProject()
        service = FlowService(project)
        partitions = service.list_dataset_partitions("dataset_1")
        self.assertEqual(partitions["dataset"], "dataset_1")
        self.assertIn("all", partitions["partitions"])

        preview = service.clear_partition("dataset_1", "p1", dry_run=True)
        self.assertTrue(preview["dry_run"])

        applied = service.clear_partition("dataset_1", "p1", dry_run=False)
        self.assertTrue(applied["applied"])

        links = service.list_datasets_links("dataset_1", as_type="objects")
        self.assertEqual(links["as_type"], "objects")

    def test_jobs_list_get_run(self) -> None:
        project = FakeProject()
        service = JobsService(project)
        listed = service.list()
        self.assertEqual(len(listed["jobs"]), 1)
        self.assertEqual(listed["jobs"][0]["job_id"], "job_1")

        details = service.get("job_1")
        self.assertEqual(details["job_id"], "job_1")

        run_preview = service.run("recipe_1", dry_run=True)
        self.assertTrue(run_preview["dry_run"])

    def test_library_write_dry_run_does_not_mutate(self) -> None:
        project = FakeProject()
        service = LibrariesService(project)
        result = service.write("/lib/sample.py", "print('new')\n", dry_run=True)
        self.assertTrue(result["changed"])
        self.assertTrue(result["dry_run"])
        self.assertEqual(project.library.store["/lib/sample.py"], "print('old')\n")

    def test_recipe_write_dry_run_does_not_save(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.write("recipe_1", "print('new')\n", dry_run=True)
        self.assertTrue(result["changed"])
        self.assertFalse(project.recipe.settings.saved)

    def test_recipe_list_returns_names(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.list()
        self.assertEqual(result["project_key"], project.project_key)
        self.assertEqual(result["recipes"][0]["name"], "recipe_1")

    def test_recipe_list_supports_as_type_objects(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.list(as_type="objects")
        self.assertEqual(result["as_type"], "objects")
        self.assertEqual(result["recipes"][0]["name"], "recipe_1")

    def test_recipe_list_rejects_invalid_as_type(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        with self.assertRaises(ValidationError):
            service.list(as_type="unsupported")  # type: ignore[arg-type]

    def test_recipe_get_settings_returns_payload_and_raw(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.get_settings("recipe_1")
        self.assertEqual(result["payload"], "print('old')\n")
        self.assertEqual(result["settings"]["payload"], "print('old')\n")

    def test_recipe_create_reports_existing_without_mutation(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        preview = service.create_python(
            name="recipe_1",
            inputs=[],
            output_dataset="output_ds",
            connection="FS",
            script="print('recipe')",
            dry_run=True,
        )
        self.assertTrue(preview["exists_already"])
        self.assertTrue(preview["dry_run"])
        self.assertIn("Use recipe write", preview["note"])
        with self.assertRaises(ValidationError):
            service.create_python(
                name="recipe_1",
                inputs=[],
                output_dataset="output_ds",
                connection="FS",
                script="print('recipe')",
                dry_run=False,
            )

    def test_recipe_create_overwrite_existing_with_payload(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        preview = service.create_python(
            name="recipe_1",
            inputs=["in_ds"],
            output_dataset="out_ds",
            connection="FS",
            script="print('updated recipe')",
            dry_run=True,
            overwrite_existing=True,
        )
        self.assertTrue(preview["exists_already"])
        self.assertTrue(preview["dry_run"])
        self.assertIn("overwrite-existing=true", preview["note"])

        result = service.create_python(
            name="recipe_1",
            inputs=["in_ds"],
            output_dataset="out_ds",
            connection="FS",
            script="print('updated recipe')",
            dry_run=False,
            overwrite_existing=True,
        )
        self.assertTrue(result["applied"])
        self.assertTrue(result["changed"])
        self.assertTrue(project.recipe.settings.saved)
        self.assertEqual(project.recipe.settings.payload, "print('updated recipe')")

    def test_recipe_create_python_uses_builder_chain(self) -> None:
        project = Mock()
        project.project_key = "DSS_DEV"
        project.list_recipes.return_value = []
        builder = Mock(name="RecipeBuilder")
        builder.with_input.return_value = builder
        builder.with_new_output_dataset.return_value = builder
        builder.with_script.return_value = builder
        created = Mock(name="CreatedRecipe")
        created.name = "new_recipe"
        builder.create.return_value = created
        project.new_recipe.return_value = builder

        service = RecipesService(project)
        result = service.create_python(
            name="new_recipe",
            inputs=["in_ds1", "in_ds2"],
            output_dataset="out_ds",
            connection="FS_MANAGED",
            script="print('hello')",
            dry_run=False,
            overwrite_output=True,
        )

        project.new_recipe.assert_called_once_with("python", name="new_recipe")
        builder.with_input.assert_any_call("in_ds1")
        builder.with_input.assert_any_call("in_ds2")
        builder.with_new_output_dataset.assert_called_once_with("out_ds", connection="FS_MANAGED", overwrite=True)
        builder.with_script.assert_called_once_with("print('hello')")
        builder.create.assert_called_once_with()
        self.assertEqual(result["recipe_name"], "new_recipe")
        self.assertTrue(result["applied"])

    def test_recipe_delete_dry_run_does_not_delete(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.delete("recipe_1", dry_run=True)
        self.assertFalse(project.recipe.deleted)
        self.assertTrue(result["dry_run"])
        self.assertTrue(result["changed"])

    def test_recipe_delete_applies(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.delete("recipe_1", dry_run=False)
        self.assertTrue(project.recipe.deleted)
        self.assertTrue(result["applied"])

    def test_recipe_patch_settings_dry_run_does_not_save(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.patch_settings("recipe_1", {"payload": "print('patched')"}, dry_run=True)
        self.assertTrue(result["changed"])
        self.assertFalse(project.recipe.settings.saved)

    def test_recipe_patch_settings_applies_and_saves(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.patch_settings("recipe_1", {"payload": "print('patched')"}, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(project.recipe.settings.payload, "print('patched')")
        self.assertTrue(project.recipe.settings.saved)

    def test_recipe_replace_input_and_set_code_env(self) -> None:
        project = FakeProject()
        project.recipe.settings.inputs = ["input_a", "input_b"]
        service = RecipesService(project)
        has_input = service.has_input("recipe_1", "input_a")
        self.assertTrue(has_input)
        replaced = service.replace_input("recipe_1", old_input="input_a", new_input="input_c", dry_run=False)
        self.assertTrue(replaced["applied"])
        self.assertIn("input_c", project.recipe.settings.inputs)
        self.assertNotIn("input_a", project.recipe.settings.inputs)

        env_result = service.set_code_env("recipe_1", code_env="PYTHON_311", dry_run=False)
        self.assertTrue(env_result["applied"])
        self.assertEqual(project.recipe.settings.raw_data.get("codeEnv"), "PYTHON_311")
        self.assertTrue(project.recipe.settings.saved)

    def test_recipe_rename_dry_run_does_not_mutate(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.rename("recipe_1", new_name="recipe_renamed", dry_run=True)
        self.assertTrue(result["changed"])
        self.assertTrue(result["dry_run"])
        self.assertEqual(project.recipe.name, "recipe_1")

    def test_recipe_rename_applies(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.rename("recipe_1", new_name="recipe_renamed", dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(project.recipe.name, "recipe_renamed")

    def test_recipe_metadata_read_and_set(self) -> None:
        project = FakeProject()
        project.recipe.metadata = {"owner": "data-engineering"}
        service = RecipesService(project)
        metadata = service.metadata("recipe_1")
        self.assertEqual(metadata["metadata"]["owner"], "data-engineering")
        dry = service.set_metadata("recipe_1", {"owner": "ml-team"}, dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(project.recipe.metadata["owner"], "data-engineering")
        applied = service.set_metadata("recipe_1", {"owner": "ml-team"}, dry_run=False)
        self.assertTrue(applied["applied"])
        self.assertEqual(project.recipe.metadata["owner"], "ml-team")

    def test_recipe_status_detail_helpers(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        self.assertEqual(service.status_messages("recipe_1")["messages"][0]["title"], "No issues")
        self.assertEqual(service.status_messages("recipe_1", as_objects=True)["messages"][0]["title"], "No issues")
        self.assertEqual(service.status_selected_engine_details("recipe_1")["selected_engine_details"]["type"], "SPARK")
        self.assertEqual(service.status_engines_details("recipe_1")["engines_details"][1]["type"], "RAY")
        self.assertEqual(service.status_severity("recipe_1")["status_severity"], "SUCCESS")

    def test_recipe_payload_helpers(self) -> None:
        project = FakeProject()
        project.recipe.settings.json_payload = {"k": "v"}
        service = RecipesService(project)
        payload = service.get_payload("recipe_1")
        self.assertEqual(payload["payload"], "print('old')\n")
        json_payload = service.get_json_payload("recipe_1")
        self.assertEqual(json_payload["payload"]["k"], "v")
        result = service.set_payload("recipe_1", "print('new')", dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(project.recipe.settings.payload, "print('new')")
        set_json = service.set_json_payload("recipe_1", {"k": "updated"}, dry_run=False)
        self.assertTrue(set_json["applied"])
        self.assertEqual(project.recipe.settings.json_payload["k"], "updated")

    def test_recipe_set_code_env_use_builtin(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.set_code_env("recipe_1", use_builtin=True, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(project.recipe.settings.raw_data["codeEnv"], "BUILTIN")

    def test_recipe_input_output_helpers(self) -> None:
        project = FakeProject()
        project.recipe.settings.outputs = ["output_a"]
        service = RecipesService(project)
        self.assertEqual(service.get_recipe_inputs("recipe_1")["inputs"]["main"], [])
        self.assertEqual(service.get_recipe_outputs("recipe_1")["outputs"]["main"], ["output_a"])
        self.assertIsInstance(service.get_recipe_params("recipe_1")["params"], dict)

    def test_recipe_output_and_flat_ref_helpers(self) -> None:
        project = FakeProject()
        project.recipe.settings.outputs = ["output_a"]
        service = RecipesService(project)
        self.assertTrue(service.has_output("recipe_1", "output_a"))
        replaced = service.replace_output("recipe_1", old_output="output_a", new_output="output_b", dry_run=False)
        self.assertTrue(replaced["applied"])
        self.assertEqual(project.recipe.settings.outputs, ["output_b"])
        self.assertEqual(service.get_flat_input_refs("recipe_1")["input_refs"], [])
        self.assertEqual(service.get_flat_output_refs("recipe_1")["output_refs"], ["output_b"])

    def test_recipe_discussions_continuous_activity_and_move_to_zone(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        discussions = service.discussions("recipe_1")
        activity = service.continuous_activity("recipe_1")
        self.assertEqual(discussions["discussions"]["comments"], [])
        self.assertEqual(activity["continuous_activity"]["active"], False)
        zone_preview = service.move_to_zone("recipe_1", zone="TEST", dry_run=True)
        self.assertTrue(zone_preview["dry_run"])
        zone_applied = service.move_to_zone("recipe_1", zone="TEST", dry_run=False)
        self.assertTrue(zone_applied["applied"])
        self.assertEqual(project.recipe.moved_zone, "TEST")

    def test_recipe_add_input_and_output(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        before_inputs = len(project.recipe.settings.inputs)
        before_outputs = len(project.recipe.settings.outputs)
        dry = service.add_input("recipe_1", input_ref="new_input", dry_run=True)
        self.assertEqual(len(project.recipe.settings.inputs), before_inputs)
        self.assertTrue(dry["dry_run"])
        service.add_input("recipe_1", input_ref="new_input", dry_run=False)
        service.add_output("recipe_1", output_ref="new_output", dry_run=False)
        self.assertIn("new_input", project.recipe.settings.inputs)
        self.assertIn("new_output", project.recipe.settings.outputs)
        self.assertEqual(len(project.recipe.settings.inputs), before_inputs + 1)
        self.assertEqual(len(project.recipe.settings.outputs), before_outputs + 1)

    def test_recipe_schema_updates_can_apply(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.schema_updates("recipe_1", apply_updates=True, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertTrue(result["any_action_required"])
        self.assertIn("updates", result)

    def test_dataset_list_get_definition_and_set_definition(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        listed = service.list()
        self.assertEqual(listed["project_key"], project.project_key)
        self.assertEqual(listed["datasets"][0]["name"], "dataset_1")

        definition = service.get_definition("dataset_1")
        self.assertEqual(definition["dataset"], "dataset_1")
        self.assertEqual(definition["definition"]["type"], "Filesystem")

        changed = service.set_definition("dataset_1", {"type": "Parquet"}, dry_run=True)
        self.assertTrue(changed["dry_run"])

        applied = service.set_definition("dataset_1", {"type": "Parquet"}, dry_run=False)
        self.assertTrue(applied["applied"])
        self.assertEqual(project.datasets["dataset_1"].definition["type"], "Parquet")

    def test_dataset_create_variants_and_mutations(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        self.assertNotIn("dataset_sql", project.datasets)
        preview = service.create_sql_table_dataset(
            name="dataset_sql",
            dataset_type="SQL",
            connection="conn_1",
            table="schema.table",
            schema="schema",
            dry_run=True,
        )
        self.assertTrue(preview["dry_run"])

        created = service.create_sql_table_dataset(
            name="dataset_sql",
            dataset_type="SQL",
            connection="conn_1",
            table="schema.table",
            schema="schema",
            dry_run=False,
        )
        self.assertTrue(created["applied"])
        self.assertEqual(created["created_dataset"], "dataset_sql")
        self.assertIn("dataset_sql", project.datasets)

        copy = service.copy_to("dataset_1", "dataset_copy", dry_run=False)
        self.assertTrue(copy["applied"])
        self.assertEqual(project.datasets["dataset_1"].copy_calls[0][0], "dataset_copy")

        clear = service.clear("dataset_1", partitions=["p1"], dry_run=True)
        self.assertTrue(clear["dry_run"])
        apply_clear = service.clear("dataset_1", partitions=["p1"], dry_run=False)
        self.assertTrue(apply_clear["applied"])
        self.assertEqual(project.datasets["dataset_1"].clear_calls[-1], ["p1"])

    def test_dataset_upload_file_dry_run_and_apply(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        preview = service.uploaded_add_file("dataset_1", fp=b"abc", filename="sample.bin", dry_run=True)
        self.assertTrue(preview["dry_run"])

        payload = b"binary-content"
        result = service.uploaded_add_file("dataset_1", fp=payload, filename="sample.bin", dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(project.datasets["dataset_1"].upload_calls[-1], "sample.bin")

    def test_scenario_list_get_status_run_and_duration(self) -> None:
        project = FakeProject()
        service = ScenariosService(project)
        listed = service.list()
        self.assertEqual(listed["project_key"], project.project_key)
        self.assertEqual(listed["scenarios"][0]["id"], "scenario_1")

        details = service.get("scenario_1")
        self.assertEqual(details["scenario_id"], "scenario_1")
        self.assertEqual(details["status"]["state"], "READY")

        settings = service.settings("scenario_1")
        self.assertEqual(settings["scenario_id"], "scenario_1")

        run = service.run("scenario_1", dry_run=False)
        self.assertTrue(run["applied"])
        self.assertEqual(run["run"]["runId"], "run_now")
        self.assertTrue(run["changed"])

        run_and_wait = service.run_and_wait("scenario_1", dry_run=False)
        self.assertTrue(run_and_wait["applied"])
        self.assertTrue(run_and_wait["changed"])
        self.assertEqual(run_and_wait["run_id"], "run_wait")

        last_runs = service.last_runs("scenario_1", limit=1)
        self.assertEqual(len(last_runs["runs"]), 1)

        last_finished = service.last_finished_run("scenario_1")
        self.assertEqual(last_finished["run"]["run_id"], "run_recent_2")
        last_successful = service.last_successful_run("scenario_1")
        self.assertEqual(last_successful["run"]["run_id"], "run_recent_2")
        current_run = service.current_run("scenario_1")
        self.assertEqual(current_run["run"]["run_id"], "run_current")
        run_by_id = service.get_run("scenario_1", "run_123")
        self.assertEqual(run_by_id["run_id"], "run_123")
        avg = service.average_duration("scenario_1", limit=4)
        self.assertEqual(avg["average_duration"], 49.2)

    def test_scenario_run_summary_includes_failing_steps_from_dict_steps(self) -> None:
        class Step:
            def __init__(self, outcome: str, step_id: str, result: dict[str, str]) -> None:
                self.outcome = outcome
                self.step_id = step_id
                self.result = result

        class Run:
            def get_info(self) -> dict[str, object]:
                return {
                    "scenario": {"projectKey": "DSS_DEV", "id": "scenario_failed"},
                    "runId": "run_failed",
                    "result": {"outcome": "FAILED"},
                    "start": 1,
                    "end": 2,
                }

            def get_details(self) -> dict[str, object]:
                return {
                    "stepRuns": [
                        Step("FAILED", "step_1", {"message": "expected failure"}),
                        {"stepId": "step_2", "outcome": "SUCCEEDED", "result": {"message": "ok"}},
                    ],
                }

        project = FakeProject()
        scenario = project.get_scenario("scenario_1")
        scenario.run_and_wait = lambda params=None, no_fail=False: Run()  # type: ignore[method-assign]

        service = ScenariosService(project)
        summary = service.run_and_wait("scenario_1", dry_run=False)
        self.assertEqual(summary["scenario_id"], "scenario_failed")
        self.assertEqual(summary["run_id"], "run_failed")
        self.assertEqual(summary["outcome"], "FAILED")
        self.assertEqual(len(summary["failing_steps"]), 1)
        self.assertEqual(summary["failing_steps"][0]["step_id"], "step_1")
        self.assertEqual(summary["failing_steps"][0]["outcome"], "FAILED")

    def test_recipe_run_supports_job_options(self) -> None:
        project = FakeProject()
        service = RecipesService(project)
        result = service.run(
            "recipe_1",
            job_type="FULL_RECURSIVE_BUILD",
            partitions=["p1", "p2"],
            wait=False,
            no_fail=True,
            dry_run=False,
        )
        self.assertEqual(result["job_type"], "FULL_RECURSIVE_BUILD")
        self.assertEqual(result["partitions"], ["p1", "p2"])
        self.assertEqual(result["job_status"]["job_type"], "FULL_RECURSIVE_BUILD")
        self.assertTrue(result["applied"])

    def test_agent_create_for_tools_using_requires_plugin_agent_type(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        with self.assertRaises(ValidationError):
            service.create(
                name="tool_agent",
                agent_type="TOOLS_USING_AGENT",
                dry_run=False,
            )

    def test_agent_create_for_plugin_agent_requires_plugin_agent_type(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        with self.assertRaises(ValidationError) as ctx:
            service.create(
                name="plugin_agent",
                agent_type="PLUGIN_AGENT",
                dry_run=False,
            )
        self.assertIn("plugin_agent_type is required", str(ctx.exception))

    def test_agent_create_for_plugin_agent_includes_plugin_agent_type(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        result = service.create(
            name="plugin_agent",
            agent_type="PLUGIN_AGENT",
            plugin_agent_type="my_plugin_type",
            dry_run=False,
        )
        self.assertTrue(result["applied"])
        self.assertEqual(result["agent_id"], "plugin_agent_PLUGIN_AGENT")

    def test_webapp_create_reports_capability_in_dry_run(self) -> None:
        project = FakeProject()
        result = WebappsService(project).create(name="webapp-1", webapp_type="STREAMLIT", dry_run=True)
        self.assertFalse(result["supports_create"])
        self.assertEqual(result["name"], "webapp-1")
        self.assertEqual(result["type"], "STREAMLIT")

    def test_webapp_create_with_apply_uses_create_endpoint_when_supported(self) -> None:
        project = FakeProject()
        project.client = FakeWebappCreateClient(supports_post=True)
        service = WebappsService(project)
        result = service.create(name="webapp-1", webapp_type="STREAMLIT", dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(result["webapp_id"], "webapp-created")
        self.assertEqual(project.client.post_body["name"], "webapp-1")
        self.assertEqual(project.client.post_body["type"], "STREAMLIT")

    def test_webapp_patch_dry_run_does_not_save(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.patch("webapp_1", {"params": {"code": "new"}}, dry_run=True)
        self.assertTrue(result["changed"])
        self.assertFalse(project.webapp.settings.saved)

    def test_webapp_call_backend_dry_run_preview(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.call_backend("webapp_1", path="/health", method="GET", dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["path"], "/health")
        self.assertEqual(result["method"], "GET")
        self.assertEqual(project.webapp.backend.session.calls, [])

    def test_webapp_call_backend_get_executes(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.call_backend(
            "webapp_1",
            path="/health",
            method="GET",
            timeout_seconds=12,
            dry_run=False,
        )
        self.assertEqual(result["status_code"], 200)
        self.assertTrue(result["ok"])
        self.assertEqual(project.webapp.backend.session.calls, [("GET", "http://dss/webapp/health", 12, None)])

    def test_webapp_call_backend_post_executes_with_payload(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.call_backend(
            "webapp_1",
            path="/query",
            method="POST",
            payload={"message": "hello"},
            dry_run=False,
        )
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(result["method"], "POST")
        self.assertEqual(
            project.webapp.backend.session.calls,
            [("POST", "http://dss/webapp/query", 30, {"message": "hello"})],
        )

    def test_webapp_call_backend_allows_options(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.call_backend(
            "webapp_1",
            path="/",
            method="OPTIONS",
            dry_run=False,
        )
        self.assertEqual(result["method"], "OPTIONS")
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(
            project.webapp.backend.session.calls,
            [("OPTIONS", "http://dss/webapp/", 30, None)],
        )

    def test_webapp_call_backend_rejects_unsupported_method(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        with self.assertRaises(ValidationError):
            service.call_backend("webapp_1", path="/health", method="TRACE", dry_run=True)

    def test_webapp_list_uses_project_key_only(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.list()
        self.assertEqual(result["project_key"], project.project_key)
        self.assertEqual(result["webapps"][0]["id"], "webapp_1")
        self.assertEqual(result["webapps"][0]["name"], "my_webapp")

    def test_webapp_list_accepts_as_type_objects(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.list(as_type="objects")
        self.assertEqual(result["as_type"], "objects")
        self.assertEqual(len(result["webapps"]), 1)

    def test_webapp_list_rejects_invalid_as_type(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        with self.assertRaises(ValidationError):
            service.list(as_type="unsupported")  # type: ignore[arg-type]

    def test_webapp_list_supports_api_style_dict_items(self) -> None:
        project = FakeProject()

        def list_webapps(as_type: str = "listitems") -> list[dict[str, str]]:
            if as_type != "listitems":
                return [{"id": "webapp_1", "name": "my_webapp", "projectKey": "DSS_DEV"}]
            return [{"id": "webapp_1", "name": "my_webapp", "projectKey": "DSS_DEV"}]

        project.list_webapps = list_webapps  # type: ignore[method-assign]
        service = WebappsService(project)
        result = service.list()
        self.assertEqual(result["webapps"][0], {"id": "webapp_1", "name": "my_webapp", "project_key": "DSS_DEV"})

    def test_webapp_list_as_objects_uses_to_webapp_when_available(self) -> None:
        project = FakeProject()

        def list_webapps(as_type: str = "listitems") -> list[Any]:
            return [FakeLegacyWebappListItem("webapp_1", "my_webapp", project.project_key)]

        project.list_webapps = list_webapps  # type: ignore[method-assign]
        service = WebappsService(project)
        result = service.list(as_type="objects")
        self.assertEqual(result["webapps"][0], {"id": "webapp_1", "name": "my_webapp", "project_key": "DSS_DEV"})

    def test_webapp_get_includes_normalized_state(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.get("webapp_1")
        self.assertEqual(result["state"]["running"], True)
        self.assertEqual(result["state"]["raw"]["webAppId"], "webapp_1")

    def test_webapp_get_state_only(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.get_state("webapp_1")
        self.assertEqual(result["webapp_id"], "webapp_1")
        self.assertEqual(result["state"]["running"], True)

    def test_webapp_get_backend_client_exposes_base_url(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.get_backend_client("webapp_1")
        self.assertEqual(result["base_url"], "http://dss/webapp")
        self.assertTrue(result["has_session"])
        self.assertEqual(result["state"]["running"], True)

    def test_webapp_restart_honors_wait_flag(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.restart("webapp_1", wait=False, dry_run=False)
        self.assertFalse(result["waited"])
        self.assertEqual(project.webapp.restart_calls, 1)
        self.assertIsNone(result["result"])

    def test_webapp_stop_does_not_run_during_dry_run(self) -> None:
        project = FakeProject()
        service = WebappsService(project)
        result = service.stop("webapp_1", dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertEqual(project.webapp.stop_calls, 0)

    def test_plugin_list_get_and_installations(self) -> None:
        client = FakeDSSClientForPlugins()
        service = PluginsService(client)

        listed = service.list()
        self.assertEqual(listed["count"], 2)
        self.assertEqual(listed["plugins"][0]["id"], "plugin_1")

        plugin = service.get("plugin_1")
        self.assertEqual(plugin["plugin_id"], "plugin_1")
        self.assertEqual(plugin["settings"]["id"], "plugin_1")

        dry = service.install_from_store(plugin_id="plugin_store", dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(client.installs, [])

        applied = service.install_from_store(plugin_id="plugin_store", dry_run=False)
        self.assertTrue(applied["applied"])
        self.assertEqual(client.installs, ["plugin_store"])

        git = service.install_from_git(
            repository_url="https://example.com/plugin.git",
            checkout="main",
            subpath="plugins/plugin_x",
            dry_run=False,
        )
        self.assertTrue(git["applied"])
        self.assertIn("git:https://example.com/plugin.git:main:plugins/plugin_x", client.installs)

        with open(__file__, "rb") as stream:
            archive_apply = service.install_from_archive(fp=stream, dry_run=False)
        self.assertTrue(archive_apply["applied"])
        self.assertEqual(client.archive_installs, ["started"])

    def test_plugin_settings_patch_and_project_settings(self) -> None:
        client = FakeDSSClientForPlugins()
        service = PluginsService(client)
        plugin = client.get_plugin("plugin_1")

        settings_dry = service.patch_settings("plugin_1", {"description": "new"}, dry_run=True)
        self.assertTrue(settings_dry["dry_run"])
        self.assertFalse(plugin.settings.saved)

        settings_apply = service.patch_settings(
            "plugin_1",
            {"description": "new"},
            dry_run=False,
        )
        self.assertTrue(settings_apply["applied"])
        self.assertTrue(plugin.settings.saved)
        self.assertEqual(settings_apply["plugin_id"], "plugin_1")

        project_settings_dry = service.patch_project_settings(
            "plugin_1",
            {"enabled": True},
            project_key="DSS_DEV",
            dry_run=True,
        )
        self.assertTrue(project_settings_dry["dry_run"])
        self.assertEqual(project_settings_dry["project_key"], "DSS_DEV")

        project_settings = service.patch_project_settings(
            "plugin_1",
            {"enabled": True},
            project_key="DSS_DEV",
            dry_run=False,
        )
        self.assertTrue(project_settings["applied"])

    def test_plugin_usages_and_lifecycle_and_files(self) -> None:
        client = FakeDSSClientForPlugins()
        service = PluginsService(client)
        plugin = client.get_plugin("plugin_1")

        usages = service.list_usages("plugin_1", project_key="DSS_DEV")
        self.assertEqual(usages["project_key"], "DSS_DEV")
        self.assertEqual(usages["usages"][0]["project"], "DSS_DEV")

        files = service.list_files("plugin_1")
        self.assertIn("/plugin.py", files["files"])

        file_content = service.get_file("plugin_1", path="/plugin.py")
        self.assertEqual(file_content["path"], "/plugin.py")
        self.assertIn("def run()", file_content["content"])

        put_dry = service.put_file("plugin_1", path="/plugin.py", fp=io.StringIO("print('dry-run')"), dry_run=True)
        self.assertTrue(put_dry["dry_run"])
        self.assertEqual(plugin.files["/plugin.py"], "def run(): pass")

        put_apply = service.put_file("plugin_1", path="/plugin.py", fp=io.StringIO("print('live')"), dry_run=False)
        self.assertTrue(put_apply["applied"])
        self.assertEqual(plugin.files["/plugin.py"], "print('live')")

        rename = service.rename_file("plugin_1", path="/plugin.py", new_name="renamed.py", dry_run=True)
        self.assertTrue(rename["dry_run"])
        self.assertEqual(plugin.rename_file_calls, [])

        rename_apply = service.rename_file("plugin_1", path="/plugin.py", new_name="renamed.py", dry_run=False)
        self.assertTrue(rename_apply["applied"])
        self.assertEqual(plugin.rename_file_calls, [("/plugin.py", "renamed.py")])

        move = service.move_file("plugin_1", path="/plugin.py", new_path="/moved/plugin.py", dry_run=True)
        self.assertTrue(move["dry_run"])
        self.assertEqual(plugin.move_file_calls, [])

        move_apply = service.move_file(
            "plugin_1",
            path="/plugin.py",
            new_path="/moved/plugin.py",
            dry_run=False,
        )
        self.assertTrue(move_apply["applied"])
        self.assertEqual(plugin.move_file_calls, [("/plugin.py", "/moved/plugin.py")])

        delete = service.delete("plugin_1", dry_run=True)
        self.assertTrue(delete["dry_run"])
        self.assertFalse(bool(plugin.delete_called["called"]))

        delete_applied = service.delete("plugin_1", dry_run=False)
        self.assertTrue(delete_applied["applied"])
        self.assertTrue(plugin.delete_called["called"])

    def test_plugin_code_env_actions(self) -> None:
        client = FakeDSSClientForPlugins()
        service = PluginsService(client)
        plugin = client.get_plugin("plugin_1")

        set_env_dry = service.set_code_env("plugin_1", "py311", dry_run=True)
        self.assertTrue(set_env_dry["dry_run"])
        self.assertNotEqual(plugin.settings.get_raw().get("codeEnv"), "py311")

        set_env = service.set_code_env("plugin_1", "py311", dry_run=False)
        self.assertTrue(set_env["applied"])
        self.assertEqual(plugin.settings.get_raw().get("codeEnv"), "py311")

        create_env = service.create_code_env(
            "plugin_1",
            python_interpreter="python3.11",
            conda=True,
            wait=False,
            dry_run=True,
        )
        self.assertTrue(create_env["dry_run"])

        create_env_apply = service.create_code_env(
            "plugin_1",
            python_interpreter="python3.11",
            conda=True,
            wait=True,
            dry_run=False,
        )
        self.assertTrue(create_env_apply["applied"])
        self.assertIsNotNone(create_env_apply["future"])

        update_from_store = service.update_from_store("plugin_1", dry_run=False)
        self.assertTrue(update_from_store["applied"])

        update_from_git = service.update_from_git(
            "plugin_1",
            repository_url="https://example.com/plugin.git",
            checkout="main",
            dry_run=False,
        )
        self.assertTrue(update_from_git["applied"])

        with open(__file__, "rb") as stream:
            update_from_zip = service.update_from_zip("plugin_1", fp=stream, dry_run=False)
        self.assertTrue(update_from_zip["applied"])

        update_env = service.update_code_env("plugin_1", dry_run=False)
        self.assertTrue(update_env["applied"])

    def test_agent_query_uses_system_and_user_messages(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        result = service.query("agent_1", message="ping", system_message="system")
        self.assertTrue(result["success"])
        self.assertEqual(project.agent.llm.completion.messages[0], ("system", "system"))
        self.assertEqual(project.agent.llm.completion.messages[1], ("user", "ping"))

    def test_agent_query_supports_memory_and_validation_context(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        result = service.query(
            "agent_1",
            message="what is next?",
            system_message="be concise",
            memory_fragment={"step": "history"},
            tool_validation_requests=[{"validation_request_id": "req-1"}],
            tool_validation_responses=[{"validation_request_id": "req-1", "validated": True}],
        )
        self.assertTrue(result["success"])
        completion = project.agent.llm.completion
        self.assertEqual(completion.memory_fragment, {"step": "history"})
        self.assertEqual(completion.tool_validation_requests, [{"validation_request_id": "req-1"}])
        self.assertEqual(
            completion.tool_validation_responses[0],
            {"validation_request_id": "req-1", "validated": True, "arguments": None},
        )

    def test_agent_query_supports_tool_calls(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        result = service.query(
            "agent_1",
            message="run tool",
            tool_calls=[{"name": "search", "id": "tool-1"}],
        )
        self.assertTrue(result["success"])
        self.assertEqual(project.agent.llm.completion.tool_calls, [{"name": "search", "id": "tool-1"}])

    def test_agent_list_llms_and_versions(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        llms = service.list_llms(only_agent_ids=True)
        self.assertEqual(llms["project_key"], project.project_key)
        self.assertEqual(len(llms["llms"]), 1)
        self.assertEqual(llms["llms"][0]["id"], "agent:llm-local")
        versions = service.list_versions("agent_1")
        self.assertEqual(versions["project_key"], project.project_key)
        self.assertEqual(versions["version_ids"], ["v1", "v2"])

    def test_agent_version_settings_and_updates(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        result = service.get_version_settings("agent_1", version_id="v1")
        self.assertEqual(result["agent_id"], "agent_1")
        self.assertEqual(result["version_id"], "v1")
        self.assertIn("tool_1", result["tools"])

        set_llm_dry = service.set_version_llm("agent_1", llm_id="llm-test", version_id="v1", dry_run=True)
        self.assertTrue(set_llm_dry["dry_run"])
        self.assertEqual(result["llm_id"], "llm-default")
        self.assertNotEqual(set_llm_dry.get("before_llm_id"), set_llm_dry.get("after_llm_id"))

        set_llm_apply = service.set_version_llm("agent_1", llm_id="llm-test", version_id="v1", dry_run=False)
        self.assertTrue(set_llm_apply["applied"])
        self.assertEqual(set_llm_apply["after_llm_id"], "llm-test")

        add_tool = service.add_tool_to_version("agent_1", "tool_2", version_id="v1", dry_run=False)
        self.assertTrue(add_tool["applied"])

        add_tool_dry = service.add_tool_to_version("agent_1", "tool_2", version_id="v1", dry_run=True)
        self.assertTrue(add_tool_dry["dry_run"])
        self.assertFalse(add_tool_dry["changed"])

    def test_agent_status_wake_up_shutdown_and_delete(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        status = service.status("agent_1")
        self.assertEqual(status["agent_id"], "agent_1")
        self.assertEqual(status["status"]["status"], "READY")
        self.assertEqual(project.agent.last_status, {"version_id": None})

        wake = service.wake_up("agent_1", version_id="v1", dry_run=True)
        self.assertTrue(wake["dry_run"])
        self.assertIsNone(project.agent.last_wake_up)

        shutdown = service.shutdown("agent_1", version_id="v1", force=True, dry_run=False)
        self.assertTrue(shutdown["applied"])
        self.assertEqual(project.agent.last_shutdown, {"version_id": "v1", "force": True})

        deleted = service.delete("agent_1", dry_run=False)
        self.assertTrue(deleted["applied"])
        self.assertTrue(project.agent.last_deleted)

    def test_tool_run_passes_validation_payload(self) -> None:
        project = FakeProject()
        service = ToolsService(project)
        result = service.run(
            "tool_1",
            input_text="hello",
            context={"locale": "en"},
            subtool_name="math_tool",
            memory_fragment={"step": "init"},
            tool_validation_requests=[{"id": "req-1"}],
            tool_validation_responses=[{"id": "req-1", "status": "ok"}],
        )
        self.assertTrue(result["result"]["ok"])
        self.assertEqual(project.list_agent_tools()[0].id, "tool_1")
        tool = project.get_agent_tool("tool_1")
        assert tool.last_run is not None
        self.assertEqual(tool.last_run["context"], {"locale": "en"})
        self.assertEqual(tool.last_run["subtool_name"], "math_tool")
        self.assertEqual(tool.last_run["memory_fragment"], {"step": "init"})
        self.assertEqual(tool.last_run["tool_validation_requests"], [{"id": "req-1"}])
        self.assertEqual(tool.last_run["tool_validation_responses"], [{"id": "req-1", "status": "ok"}])

    def test_tool_as_langchain_structured_tool(self) -> None:
        project = FakeProject()
        service = ToolsService(project)
        result = service.as_langchain_structured_tool("tool_1", context={"thread": "abc"})
        self.assertEqual(result["project_key"], project.project_key)
        self.assertEqual(result["structured_tool"]["tool_id"], "tool_1")
        tool = project.get_agent_tool("tool_1")
        self.assertEqual(tool.last_langchain_context, {"thread": "abc"})

    def test_tool_describe_tool_call(self) -> None:
        project = FakeProject()
        service = ToolsService(project)
        result = service.describe_tool_call(
            "tool_1",
            input_text="hi",
            descriptor={"name": "test"},
            context={"thread": "abc"},
            subtool_name="subtool",
        )
        self.assertEqual(result["description"], "described")
        tool = project.get_agent_tool("tool_1")
        self.assertEqual(tool.last_tool_call["input_text"], "hi")
        self.assertEqual(tool.last_tool_call["descriptor"]["name"], "test")
        self.assertEqual(tool.last_tool_call["subtool_name"], "subtool")


    def test_tool_delete_dry_run_and_apply(self) -> None:
        project = FakeProject()
        service = ToolsService(project)
        dry = service.delete("tool_1", dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertIn("would_remove", dry)
        tool = project.get_agent_tool("tool_1")
        applied = service.delete("tool_1", dry_run=False)
        self.assertTrue(applied["applied"])
        self.assertTrue(tool.last_deleted)

    def test_deployment_inventory_and_status_control(self) -> None:
        project = FakeProject()
        service = DeploymentsService(project)

        listed = service.list_applications()
        self.assertEqual(listed["project_key"], project.project_key)
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["applications"][0]["id"], "app_1")

        dry = service.set_status("app_1", "RUNNING", dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(project._deployments["app_1"].status, "STOPPED")

        applied = service.set_status("app_1", "RUNNING", dry_run=False)
        self.assertTrue(applied["applied"])
        self.assertEqual(project._deployments["app_1"].status, "RUNNING")
        self.assertEqual(project._deployments["app_1"].status_updates, ["RUNNING"])

    def test_dashboard_inventory_and_tag_mutations(self) -> None:
        project = FakeProject()
        service = DashboardsService(project)

        listed = service.list()
        self.assertEqual(listed["project_key"], project.project_key)
        self.assertEqual(listed["dashboards"][0]["id"], "dash_1")

        details = service.get("dash_1")
        self.assertEqual(details["dashboard_id"], "dash_1")

        dry = service.set_tags("dash_1", ["ops", "ci"], dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(project._dashboards["dash_1"].tags, [])

        applied = service.set_tags("dash_1", ["ops", "ci"], dry_run=False)
        self.assertTrue(applied["applied"])
        self.assertEqual(project._dashboards["dash_1"].tags, ["ops", "ci"])

    def test_permissions_inventory_and_patch(self) -> None:
        project = FakeProject()
        service = PermissionsService(project)

        listed = service.list()
        self.assertEqual(listed["project_key"], project.project_key)
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["permissions"][0]["id"], "perm_1")

        details = service.get("perm_1")
        self.assertEqual(details["permission_id"], "perm_1")

        dry = service.patch("perm_1", {"raw": {"mode": "review"}}, dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(project._permissions["perm_1"].raw.get("raw"), {"mode": "read"})
        applied = service.patch("perm_1", {"raw": {"mode": "review"}}, dry_run=False)
        self.assertTrue(applied["applied"])
        self.assertEqual(project._permissions["perm_1"].raw.get("raw"), {"mode": "review"})
        self.assertTrue(project._permissions["perm_1"].saved)


    def test_summarize_run_extracts_failed_steps(self) -> None:
        class FakeStep(dict):
            @property
            def outcome(self) -> str:
                return self["result"]["outcome"]

        class FakeRun:
            def get_info(self) -> dict[str, object]:
                return {
                    "runId": "run_1",
                    "start": 1,
                    "end": 2,
                    "scenario": {"projectKey": "DSS_DEV", "id": "smoke"},
                    "result": {"outcome": "FAILED"},
                }

            def get_details(self) -> dict[str, object]:
                return {
                    "stepRuns": [
                        FakeStep({"stepId": "s1", "result": {"outcome": "FAILED"}}),
                        FakeStep({"stepId": "s2", "result": {"outcome": "SUCCESS"}}),
                    ]
                }

        summary = summarize_run(FakeRun())
        self.assertEqual(summary["outcome"], "FAILED")
        self.assertEqual(len(summary["failing_steps"]), 1)
        self.assertEqual(summary["failing_steps"][0]["step_id"], "s1")


def _join_path(parent: str, child: str) -> str:
    if parent == "/":
        return "/" + child.strip("/")
    return parent.rstrip("/") + "/" + child.strip("/")
