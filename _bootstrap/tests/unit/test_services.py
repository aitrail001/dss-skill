from __future__ import annotations

from dataclasses import dataclass, field
import unittest

from dku_skill.services.agents import AgentsService
from dku_skill.services.libraries import LibrariesService
from dku_skill.services.recipes import RecipesService
from dku_skill.services.scenarios import summarize_run
from dku_skill.services.webapps import WebappsService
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
    def __init__(self, payload: str) -> None:
        self.payload = payload
        self.saved = False

    def get_payload(self) -> str:
        return self.payload

    def set_payload(self, payload: str) -> None:
        self.payload = payload

    def save(self) -> None:
        self.saved = True

    def get_raw(self) -> dict[str, str]:
        return {"payload": self.payload}


class FakeRecipe:
    def __init__(self, payload: str) -> None:
        self.settings = FakeRecipeSettings(payload)

    @property
    def name(self) -> str:
        return "recipe_1"

    def get_settings(self) -> FakeRecipeSettings:
        return self.settings

    def get_status(self) -> dict[str, str]:
        return {"state": "READY"}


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


class FakeWebappBackendSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int | None]] = []

    def get(self, path: str, timeout: int | None = None) -> "_FakeWebappBackendResponse":
        self.calls.append((path, timeout))
        return _FakeWebappBackendResponse(status_code=200, ok=True, text="ok")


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

    def with_message(self, message: str, role: str = "user") -> "FakeCompletion":
        self.messages.append((role, message))
        return self

    def execute(self) -> FakeCompletionResponse:
        return FakeCompletionResponse()


class FakeLLM:
    def __init__(self) -> None:
        self.completion = FakeCompletion()

    def new_completion(self) -> FakeCompletion:
        return self.completion


class FakeAgent:
    def __init__(self, agent_id: str = "agent_1") -> None:
        self.id = agent_id
        self.llm = FakeLLM()

    def as_llm(self) -> FakeLLM:
        return self.llm


@dataclass
class FakeCreatedAgent:
    id: str = "created_agent"


class FakeTool:
    def __init__(self, tool_id: str = "tool_1", tool_type: str = "TYPE", name: str = "my_tool") -> None:
        self.id = tool_id
        self.type = tool_type
        self.name = name
        self._settings = FakeWebappSettings({"payload": "tool"})
        self._descriptor = {"type": tool_type}

    def get_settings(self) -> FakeWebappSettings:
        return self._settings

    def get_descriptor(self) -> dict[str, str]:
        return self._descriptor

    def run(self, *_args, **_kwargs) -> dict[str, str]:
        return {"ok": True, "args": _args, "kwargs": _kwargs}


@dataclass
class FakeProject:
    project_key: str = "DSS_DEV"
    client: object = field(default_factory=FakeWebappCreateClient)

    def __post_init__(self) -> None:
        self.library = FakeLibrary({"/lib/sample.py": "print('old')\n"})
        self.recipe = FakeRecipe("print('old')\n")
        self.webapp = FakeWebapp({"params": {"code": "old"}})
        self.agent = FakeAgent()

    def get_library(self) -> FakeLibrary:
        return self.library

    def get_recipe(self, recipe_name: str) -> FakeRecipe:
        return self.recipe

    def list_recipes(self) -> list[FakeRecipe]:
        return [self.recipe]

    def get_webapp(self, webapp_id: str) -> FakeWebapp:
        return self.webapp

    def get_agent(self, agent_id: str) -> FakeAgent:
        return self.agent

    def create_agent(self, name: str, agent_type: str, *, plugin_agent_type: str | None = None) -> FakeCreatedAgent:
        return FakeCreatedAgent(id=f"{name}_{agent_type}")

    def get_agent_tool(self, tool_id: str) -> FakeTool:
        return FakeTool(tool_id=tool_id)

    def list_agent_tools(self, include_shared: bool = False) -> list[FakeTool]:
        return [FakeTool(tool_id="tool_1"), FakeTool(tool_id="tool_2", name="shared")]

    def new_agent_tool(self, tool_type: str, name: str | None = None, id: str | None = None) -> FakeTool:
        return FakeTool(tool_id=id or "new_tool", tool_type=tool_type, name=name or tool_type)

    def create_agent_tool(self, *args, **kwargs) -> FakeTool:
        return FakeTool(tool_id="tool_created", tool_type=args[0] if args else "TYPE")

    def list_webapps(self, as_type: str = "listitems") -> list[FakeWebappListItem]:
        return [FakeWebappListItem("webapp_1", "my_webapp")]

    def list_agents(self) -> list[FakeAgent]:
        return [FakeAgent("agent_1")]

class ServicesTests(unittest.TestCase):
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

    def test_agent_create_for_tools_using_requires_plugin_agent_type(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        with self.assertRaises(ValidationError):
            service.create(
                name="tool_agent",
                agent_type="TOOLS_USING_AGENT",
                dry_run=False,
            )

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

    def test_agent_query_uses_system_and_user_messages(self) -> None:
        project = FakeProject()
        service = AgentsService(project)
        result = service.query("agent_1", message="ping", system_message="system")
        self.assertTrue(result["success"])
        self.assertEqual(project.agent.llm.completion.messages[0], ("system", "system"))
        self.assertEqual(project.agent.llm.completion.messages[1], ("user", "ping"))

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
