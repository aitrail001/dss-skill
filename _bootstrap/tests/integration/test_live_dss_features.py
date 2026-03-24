"""Pytest integration/e2e tests for live DSS operations."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from dku_skill.client import get_client
from dku_skill.config import load_config
from dku_skill.services import (
    AgentsService,
    LibrariesService,
    RecipesService,
    ScenariosService,
    ToolsService,
    WebappsService,
)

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

    service = ScenariosService(project)
    params = _parse_json_env("DKU_DSS_TEST_SCENARIO_PARAMS") or {}
    summary = service.run_and_wait(scenario_id, params=params, no_fail=True)
    assert summary["scenario_id"] == scenario_id
    assert summary["project_key"] == project.project_key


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


def test_agent_get_create_patch_query() -> None:
    _, _, project = _load_context()
    service = AgentsService(project)
    agent_id = _select_agent_id()
    created_for_cleanup: str | None = None
    if not agent_id:
        if not _is_mutation_enabled() or not _truthy(os.getenv("DKU_DSS_ALLOW_AGENT_CREATE")):
            pytest.skip("No agent available. Set DKU_DSS_TEST_AGENT or DKU_DSS_ALLOW_AGENT_CREATE=1.")
        created = service.create(
            name="dku-skill-live-agent",
            agent_type=os.getenv("DKU_DSS_TEST_AGENT_TYPE", "TOOLS_USING_AGENT"),
            dry_run=not _is_mutation_enabled(),
        )
        agent_id = created.get("agent_id")
        created_for_cleanup = agent_id
        assert agent_id

    get_result = service.get(agent_id)
    assert get_result["agent_id"] == agent_id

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


def test_tool_get_create_patch_run() -> None:
    _, _, project = _load_context()
    service = ToolsService(project)
    tool_id = _select_tool_id()
    created_for_cleanup: str | None = None
    if not tool_id:
        if not _is_mutation_enabled() or not _truthy(os.getenv("DKU_DSS_ALLOW_TOOL_CREATE")):
            pytest.skip("No tool available. Set DKU_DSS_TEST_TOOL or DKU_DSS_ALLOW_TOOL_CREATE=1.")
        created = service.create(
            tool_type=os.getenv("DKU_DSS_TEST_TOOL_TYPE", "PYTHON"),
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
