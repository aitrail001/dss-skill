"""Pytest integration/e2e tests for live DSS operations."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from dataikuapi.utils import DataikuException

from dku_skill.client import get_client
from dku_skill.config import load_config
from dku_skill.services import (
    AgentsService,
    LibrariesService,
    ConnectionsService,
    DatasetsService,
    FlowService,
    JobsService,
    ManagedFoldersService,
    RecipesService,
    ScenariosService,
    ToolsService,
    WebappsService,
)
from dku_skill.errors import ValidationError

pytestmark = [
    pytest.mark.integration,
    pytest.mark.e2e,
]


def _truthy(value: str | None) -> bool:
    return str(value or "").lower() in {"1", "true", "yes", "on"}


def _load_context():
    if not _truthy(os.getenv("DKU_LIVE_DSS")):
        pytest.skip("Set DKU_LIVE_DSS=1 to run live DSS tests.")

    config_path = Path(os.getenv("DKU_DSS_CONFIG", "config/dss.toml"))
    if not config_path.exists():
        pytest.skip(f"Missing DSS config file: {config_path}.")

    config = load_config(config_path)
    override_key = os.getenv("DKU_DSS_TEST_PROJECT_KEY")
    project_key = config.require_project_key(override_key)
    if not _truthy(os.getenv("DKU_DSS_ALLOW_NON_SAFE_PROJECT")) and not _looks_like_non_production_key(
        project_key
    ):
        pytest.skip(
            "Target project does not look safe for live integration tests. "
            "Set DKU_DSS_ALLOW_NON_SAFE_PROJECT=1 to override."
        )

    client = get_client(config)
    project = client.get_project(project_key)
    return config, client, project


def _looks_like_non_production_key(project_key: str) -> bool:
    return any(
        token in project_key.upper()
        for token in ("DEV", "TEST", "SANDBOX", "WORKSHOP", "DEMO")
    )


def _is_mutation_enabled() -> bool:
    return _truthy(os.getenv("DKU_DSS_ALLOW_MUTATIONS"))


def _is_run_enabled() -> bool:
    return _is_mutation_enabled() and _truthy(os.getenv("DKU_DSS_ALLOW_RUNS"))


def _select_file_path() -> str | None:
    configured_path = os.getenv("DKU_DSS_TEST_LIBRARY_PATH")
    if configured_path:
        return configured_path if configured_path.startswith("/") else f"/{configured_path}"
    return None


def _select_recipe_name() -> str | None:
    configured = os.getenv("DKU_DSS_TEST_RECIPE")
    if configured:
        return configured
    return None


def _select_webapp_id() -> str | None:
    configured = os.getenv("DKU_DSS_TEST_WEBAPP")
    if configured:
        return configured
    return None


def _select_scenario_id(config) -> str | None:
    return (
        os.getenv("DKU_DSS_TEST_SCENARIO")
        or config.defaults.scenario_id
        or os.getenv("DKU_DSS_SCENARIO_ID")
    )


def _get_accessible_connection_name(service: ConnectionsService, connections: list[dict[str, Any]]) -> str | None:
    if not connections:
        return None
    for candidate in connections:
        name = str(candidate.get("name"))
        try:
            service.get(name)
            return name
        except DataikuException:
            continue
    return None


def _select_agent_id() -> str | None:
    configured = os.getenv("DKU_DSS_TEST_AGENT")
    if configured:
        return configured
    return None


def _select_tool_id() -> str | None:
    configured = os.getenv("DKU_DSS_TEST_TOOL")
    if configured:
        return configured
    return None


def _select_dataset() -> str | None:
    configured = os.getenv("DKU_DSS_TEST_DATASET")
    if configured:
        return configured
    return None


def _select_managed_folder() -> str | None:
    configured = os.getenv("DKU_DSS_TEST_MANAGED_FOLDER")
    return configured


def _safe_noop_patch(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    for key in ("description", "title", "label", "name"):
        value = raw.get(key)
        if isinstance(value, str):
            return {key: value}
    return {}


def _safe_mutation_patch(raw: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any]] | None:
    if not isinstance(raw, dict):
        return None
    for key in ("description", "title", "label", "name"):
        value = raw.get(key)
        if isinstance(value, str):
            return {key: f"{value} (dku-skill live test)"}, {key: value}
    return None


def _parse_json_env(name: str) -> dict[str, Any] | None:
    value = os.getenv(name)
    if not value:
        return None
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError(f"{name} must be a JSON object.")
    return parsed


def _safe_dataset_patch(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    for key in ("description", "label", "name"):
        value = raw.get(key)
        if isinstance(value, str):
            return {key: f"{value} (dku-skill live test)"}
    return {}


def test_dss_connection_smoke() -> None:
    _, client, project = _load_context()
    project_key = project.project_key
    keys = client.list_project_keys()
    assert project_key in keys


def test_project_library_read_write_round_trip() -> None:
    _, _, project = _load_context()
    service = LibrariesService(project)
    _ = service.list("/")
    path = _select_file_path()
    if not path:
        pytest.skip("Set DKU_DSS_TEST_LIBRARY_PATH to a writable file.")

    before = service.read(path)["content"]
    marker = "\n# dku-skill integration test marker\n"
    mutated = f"{before}{marker}" if marker not in before else before
    changed = before != mutated

    result = service.write(path, mutated, dry_run=not _is_mutation_enabled())
    assert result["project_key"] == project.project_key
    assert result["path"] == path
    assert result["changed"] is changed

    if _is_mutation_enabled():
        assert result.get("applied", False) is True
        assert service.read(path)["content"] == mutated
        restore = service.write(path, before, dry_run=False)
        if restore["changed"]:
            assert restore.get("applied", False) is True


def test_dataset_smoke_and_settings_preview() -> None:
    _, _, project = _load_context()
    service = DatasetsService(project)

    list_result = service.list()
    assert list_result["project_key"] == project.project_key
    assert isinstance(list_result["datasets"], list)

    dataset_name = _select_dataset()
    if not dataset_name:
        pytest.skip("No deterministic dataset. Set DKU_DSS_TEST_DATASET to run dataset mutation/read tests.")

    before = service.get_settings(dataset_name)
    assert before["dataset"] == dataset_name

    patch_pair = _safe_mutation_patch(before.get("settings") if isinstance(before.get("settings"), dict) else None)
    if patch_pair is None:
        patch = _safe_dataset_patch(before.get("settings") if isinstance(before.get("settings"), dict) else None)
        rollback_payload = None
    else:
        patch, rollback_payload = patch_pair

    patch_result = service.patch_settings(dataset_name, patch, dry_run=not _is_mutation_enabled())
    assert patch_result["project_key"] == project.project_key
    assert patch_result["dataset"] == dataset_name
    assert isinstance(patch_result["changed"], bool)

    if _is_mutation_enabled() and patch_result["changed"]:
        assert patch_result.get("applied", False) is True
        if rollback_payload != patch:
            rollback = service.patch_settings(dataset_name, rollback_payload, dry_run=False)
            if rollback["changed"]:
                assert rollback.get("applied", False) is True


def test_dataset_schema_and_build_api_smoke() -> None:
    _, _, project = _load_context()
    service = DatasetsService(project)
    dataset_name = _select_dataset()
    if not dataset_name:
        pytest.skip("Set DKU_DSS_TEST_DATASET to target a deterministic dataset.")

    schema = service.get_schema(dataset_name)
    assert schema["dataset"] == dataset_name
    assert isinstance(schema["schema"], (dict, list))

    if _is_run_enabled():
        build_result = service.build(dataset_name, wait=True, no_fail=True, dry_run=not _is_mutation_enabled())
        assert build_result["dataset"] == dataset_name
        assert build_result["wait"] is True


def test_connection_inventory_read_only() -> None:
    _, client, _ = _load_context()
    service = ConnectionsService(client)
    listed = service.list()
    assert listed["count"] >= 0
    if not listed["connections"]:
        pytest.skip("No DSS connections accessible in this project")

    name = _get_accessible_connection_name(service, listed["connections"])
    if not name:
        pytest.skip("No connection detail endpoints are accessible with current credentials.")
    details = service.get(name)
    assert details["connection_name"] == name


def _scenario_exists(project, scenario_id: str | None) -> bool:
    if not scenario_id:
        return False
    try:
        ids = _list_scenarios(project)
        return scenario_id in ids
    except DataikuException:
        return False


def _list_scenarios(project) -> list[str]:
    try:
        scenarios = project.list_scenarios(as_type="listitems")
    except TypeError:
        scenarios = project.list_scenarios()
    ids: list[str] = []
    for item in scenarios:
        if isinstance(item, dict):
            candidate = item.get("id") or item.get("scenarioId") or item.get("name")
        else:
            candidate = getattr(item, "id", None) or getattr(item, "scenarioId", None) or getattr(item, "name", None)
        if isinstance(candidate, str):
            ids.append(candidate)
    return ids


def test_managed_folder_read_smoke() -> None:
    _, _, project = _load_context()
    service = ManagedFoldersService(project)
    result = service.list()
    assert "managed_folders" in result

    path = _select_managed_folder()
    if not path:
        pytest.skip("Set DKU_DSS_TEST_MANAGED_FOLDER to run managed-folder smoke tests")

    details = service.get(path)
    assert details["folder_path"] == path

    patch_payload = _safe_noop_patch(details.get("raw") if isinstance(details.get("raw"), dict) else None)
    if not patch_payload:
        patch_payload = {"description": "dku-skill managed-folder smoke"}

    patch_result = service.patch(path, patch_payload, dry_run=True)
    assert patch_result["changed"] in {True, False}


def test_flow_dataset_partitions_and_links() -> None:
    _, _, project = _load_context()
    service = FlowService(project)
    dataset = _select_dataset()
    if not dataset:
        pytest.skip("Set DKU_DSS_TEST_DATASET to run flow partition/link checks.")

    partitions = service.list_dataset_partitions(dataset)
    assert partitions["dataset"] == dataset
    assert isinstance(partitions["partitions"], list)

    links = service.list_datasets_links(dataset, as_type="objects")
    assert links["dataset"] == dataset
    assert isinstance(links["links"], list)


def test_jobs_list_and_get_read_only() -> None:
    _, _, project = _load_context()
    service = JobsService(project)
    listed = service.list()
    assert listed["project_key"] == project.project_key
    assert isinstance(listed["jobs"], list)

    if not listed["jobs"]:
        pytest.skip("No jobs available for smoke check.")

    first = listed["jobs"][0]
    job_id = str(first.get("job_id", first.get("id", "")))
    if not job_id:
        pytest.skip("First job entry has no identifier.")

    detail = service.get(job_id)
    assert detail["job_id"] == job_id


def test_recipe_payload_update_status_and_run() -> None:
    _, _, project = _load_context()
    service = RecipesService(project)
    recipe_name = _select_recipe_name()
    if not recipe_name:
        pytest.skip("No recipe available. Set DKU_DSS_TEST_RECIPE to target a deterministic recipe.")

    before = service.read(recipe_name)["payload"]
    if not isinstance(before, str):
        pytest.skip("Recipe payload is not text and cannot be safely updated in this test.")

    marker = "\n# dku-skill integration test marker\n"
    updated = f"{before}{marker}" if marker not in before else before
    result = service.write(recipe_name, updated, dry_run=not _is_mutation_enabled())
    assert result["project_key"] == project.project_key
    assert result["recipe_name"] == recipe_name
    assert result["changed"] is bool(before != updated)

    if _is_mutation_enabled() and before != updated:
        assert result.get("applied", False) is True
        assert isinstance(service.status(recipe_name)["status"], (dict, list, str, int, float, bool, type(None)))

        if _is_run_enabled():
            run_result = service.run(recipe_name, wait=True, no_fail=True)
            assert run_result["recipe_name"] == recipe_name
            assert "status" in run_result

        restore = service.write(recipe_name, before, dry_run=False)
        if restore["changed"]:
            assert restore.get("applied", False) is True
    else:
        status = service.status(recipe_name)["status"]
        assert status is not None


def test_scenario_run_and_wait() -> None:
    config, _, project = _load_context()
    if not _is_run_enabled():
        pytest.skip("Set DKU_DSS_ALLOW_MUTATIONS=1 and DKU_DSS_ALLOW_RUNS=1 to run scenario execution tests.")
    scenario_id = _select_scenario_id(config)
    if not scenario_id:
        pytest.skip("No scenario id configured. Set DKU_DSS_TEST_SCENARIO or defaults.scenario_id.")
    if not _scenario_exists(project, scenario_id):
        pytest.skip(f"Configured scenario '{scenario_id}' not found or not accessible in this project.")

    service = ScenariosService(project)
    params = _parse_json_env("DKU_DSS_TEST_SCENARIO_PARAMS") or {}
    summary = service.run_and_wait(scenario_id, params=params, no_fail=True)
    assert summary["scenario_id"] == scenario_id
    assert summary["project_key"] == project.project_key


def test_scenario_api_read_methods() -> None:
    config, _, project = _load_context()
    scenario_id = _select_scenario_id(config)
    if not scenario_id:
        candidate_scenarios = _list_scenarios(project)
        scenario_id = candidate_scenarios[0] if candidate_scenarios else None
        if not scenario_id:
            pytest.skip("No scenario configured or available in project.")
    if not _scenario_exists(project, scenario_id):
        pytest.skip(f"Configured scenario '{scenario_id}' not found or not accessible in this project.")
    service = ScenariosService(project)

    listed = service.list()
    assert listed["project_key"] == project.project_key
    assert isinstance(listed["scenarios"], list)

    details = service.get(scenario_id)
    assert details["scenario_id"] == scenario_id
    assert details["status"] is not None

    settings = service.settings(scenario_id)
    assert settings["scenario_id"] == scenario_id
    status = service.status(scenario_id)
    assert status["scenario_id"] == scenario_id

    last_runs = service.last_runs(scenario_id, limit=3)
    assert last_runs["project_key"] == project.project_key
    assert last_runs["scenario_id"] == scenario_id

    last_finished = service.last_finished_run(scenario_id)
    assert last_finished["scenario_id"] == scenario_id

    last_successful = service.last_successful_run(scenario_id)
    assert last_successful["scenario_id"] == scenario_id

    current = service.current_run(scenario_id)
    assert current["scenario_id"] == scenario_id

    if _is_run_enabled():
        run_now = service.run(scenario_id)
        assert run_now["scenario_id"] == scenario_id


def test_webapp_get_patch_restart_smoke() -> None:
    config, _, project = _load_context()
    service = WebappsService(project)
    webapp_id = _select_webapp_id()
    if not webapp_id:
        pytest.skip("No webapp available. Set DKU_DSS_TEST_WEBAPP to target a deterministic webapp.")

    get_result = service.get(webapp_id)
    assert get_result["webapp_id"] == webapp_id
    state_result = service.get_state(webapp_id)
    assert state_result["webapp_id"] == webapp_id
    assert "state" in state_result

    current_settings = get_result["settings"] if isinstance(get_result.get("settings"), dict) else {}
    mutation_data = _safe_mutation_patch(current_settings) or _safe_noop_patch(current_settings)
    if isinstance(mutation_data, tuple):
        changed_patch, restore_patch = mutation_data
    else:
        changed_patch = mutation_data
        restore_patch = changed_patch

    patch_result = service.patch(webapp_id, changed_patch, dry_run=not _is_mutation_enabled())
    assert patch_result["project_key"] == project.project_key
    assert patch_result["webapp_id"] == webapp_id

    if _is_mutation_enabled():
        if patch_result["changed"]:
            assert patch_result.get("applied", False) is True
            assert service.get(webapp_id)["settings"] is not None

        if restore_patch:
            restore_result = service.patch(webapp_id, restore_patch, dry_run=False)
            if restore_result["changed"]:
                assert restore_result.get("applied", False) is True

    restart_result = service.restart(webapp_id, dry_run=not _is_mutation_enabled())
    if _is_mutation_enabled():
        assert restart_result["applied"] is True
    else:
        assert restart_result["dry_run"] is True

    backend = service.get_backend_client(webapp_id)
    assert backend["webapp_id"] == webapp_id
    assert backend["base_url"] is not None

    smoke = service.smoke(
        webapp_id,
        path=os.getenv("DKU_DSS_TEST_WEBAPP_SMOKE_PATH", config.defaults.webapp_smoke_path),
        timeout_seconds=config.defaults.webapp_smoke_timeout_seconds,
    )
    assert smoke["webapp_id"] == webapp_id
    assert smoke["status_code"] >= 100

    backend_path = os.getenv("DKU_DSS_TEST_WEBAPP_BACKEND_PATH")
    if backend_path:
        backend_payload = _parse_json_env("DKU_DSS_TEST_WEBAPP_BACKEND_PAYLOAD")
        backend_method = os.getenv("DKU_DSS_TEST_WEBAPP_BACKEND_METHOD", "GET").upper()
        request_result = service.call_backend(
            webapp_id,
            path=backend_path,
            method=backend_method,
            payload=backend_payload,
            timeout_seconds=config.defaults.webapp_smoke_timeout_seconds,
            dry_run=not _is_mutation_enabled(),
        )
        assert request_result["webapp_id"] == webapp_id
        if _is_mutation_enabled():
            assert request_result.get("status_code") is not None


def test_agent_get_create_patch_query() -> None:
    _, _, project = _load_context()
    service = AgentsService(project)
    agent_id = _select_agent_id()
    created_for_cleanup: str | None = None
    if not agent_id:
        if not _is_mutation_enabled() or not _truthy(os.getenv("DKU_DSS_ALLOW_AGENT_CREATE")):
            pytest.skip("No agent available. Set DKU_DSS_TEST_AGENT or DKU_DSS_ALLOW_AGENT_CREATE=1.")
        agent_type = os.getenv("DKU_DSS_TEST_AGENT_TYPE", "PYTHON_AGENT")
        if agent_type in {"TOOLS_USING_AGENT", "PLUGIN_AGENT"} and not os.getenv("DKU_DSS_TEST_AGENT_PLUGIN_TYPE"):
            pytest.skip(
                f"DKU_DSS_TEST_AGENT_TYPE={agent_type} requires DKU_DSS_TEST_AGENT_PLUGIN_TYPE."
            )
        created = service.create(
            name="dku-skill-live-agent",
            agent_type=agent_type,
            plugin_agent_type=os.getenv("DKU_DSS_TEST_AGENT_PLUGIN_TYPE"),
            dry_run=not _is_mutation_enabled(),
        )
        agent_id = created.get("agent_id")
        created_for_cleanup = agent_id
        assert agent_id

    get_result = service.get(agent_id)
    assert get_result["agent_id"] == agent_id

    status = service.status(agent_id)
    assert status["agent_id"] == agent_id

    settings = get_result.get("settings") if isinstance(get_result.get("settings"), dict) else {}
    patch_data = _safe_mutation_patch(settings) or _safe_noop_patch(settings)
    restore_data = None
    if isinstance(patch_data, tuple):
        changed_patch, restore_data = patch_data
    else:
        changed_patch = patch_data
        restore_data = patch_data

    patch_result = service.patch(agent_id, changed_patch, dry_run=not _is_mutation_enabled())
    assert patch_result["agent_id"] == agent_id

    if _is_mutation_enabled() and restore_data:
        if patch_result["changed"]:
            service.patch(agent_id, restore_data, dry_run=False)

    if _truthy(os.getenv("DKU_DSS_ALLOW_AGENT_QUERY")) and not created_for_cleanup:
        query_result = service.query(
            agent_id,
            message=os.getenv("DKU_DSS_AGENT_QUERY_MESSAGE", "Return a short status summary."),
        )
        assert query_result["agent_id"] == agent_id

        if _truthy(os.getenv("DKU_DSS_ALLOW_AGENT_LIFECYCLE")) and not created_for_cleanup:
            wake = service.wake_up(agent_id, dry_run=not _is_mutation_enabled())
            assert wake["agent_id"] == agent_id
            if not _is_mutation_enabled():
                assert wake["dry_run"] is True
            else:
                shutdown = service.shutdown(agent_id, force=False, dry_run=True)
                assert shutdown["agent_id"] == agent_id


def test_agent_version_apis() -> None:
    _, _, project = _load_context()
    service = AgentsService(project)
    agent_id = _select_agent_id()
    if not agent_id:
        pytest.skip("No deterministic agent available. Set DKU_DSS_TEST_AGENT.")

    llms = service.list_llms(only_agent_ids=True)
    assert llms["project_key"] == project.project_key
    assert isinstance(llms["llms"], list)

    try:
        versions = service.list_versions(agent_id)
    except ValidationError as exc:
        pytest.skip(f"agent version APIs unavailable: {exc}")

    assert versions["agent_id"] == agent_id
    active = versions.get("active_version") or versions.get("version_ids", [None])[0]
    assert active

    settings = service.get_version_settings(agent_id, version_id=active)
    assert settings["agent_id"] == agent_id
    assert settings["version_id"] == active


def test_tool_get_create_patch_run() -> None:
    _, _, project = _load_context()
    service = ToolsService(project)
    tool_id = _select_tool_id()
    created_for_cleanup: str | None = None
    if not tool_id:
        if not _is_mutation_enabled() or not _truthy(os.getenv("DKU_DSS_ALLOW_TOOL_CREATE")):
            pytest.skip("No tool available. Set DKU_DSS_TEST_TOOL or DKU_DSS_ALLOW_TOOL_CREATE=1.")
        tool_type = os.getenv("DKU_DSS_TEST_TOOL_TYPE")
        if not tool_type:
            pytest.skip("Set DKU_DSS_TEST_TOOL_TYPE to a valid tool type when creating in this environment.")
        created = service.create(
            tool_type=tool_type,
            name="dku-skill-live-tool",
            dry_run=not _is_mutation_enabled(),
        )
        tool_id = created.get("tool_id")
        created_for_cleanup = tool_id
        assert tool_id

    get_result = service.get(tool_id)
    assert get_result["tool_id"] == tool_id

    settings = get_result.get("settings") if isinstance(get_result.get("settings"), dict) else {}
    patch_data = _safe_mutation_patch(settings) or _safe_noop_patch(settings)
    restore_data = None
    if isinstance(patch_data, tuple):
        changed_patch, restore_data = patch_data
    else:
        changed_patch = patch_data
        restore_data = patch_data

    patch_result = service.patch(tool_id, changed_patch, dry_run=not _is_mutation_enabled())
    assert patch_result["tool_id"] == tool_id

    if _is_mutation_enabled() and restore_data:
        if patch_result["changed"]:
            service.patch(tool_id, restore_data, dry_run=False)

    if _is_run_enabled() and not created_for_cleanup:
        run_result = service.run(
            tool_id,
            input_text=os.getenv("DKU_DSS_TOOL_RUN_INPUT", "Hello from dku-skill integration tests"),
            context=_parse_json_env("DKU_DSS_TOOL_RUN_CONTEXT"),
        )
        assert run_result["tool_id"] == tool_id
        assert "result" in run_result
