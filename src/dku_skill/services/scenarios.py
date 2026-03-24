"""Scenario helpers."""

from __future__ import annotations

from typing import Any, Literal

from ..errors import ValidationError


class ScenariosService:
    """Run scenarios and inspect DSS scenario execution state."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(
        self,
        *,
        as_type: Literal["listitems", "objects"] = "listitems",
    ) -> dict[str, Any]:
        if as_type not in {"listitems", "objects"}:
            raise ValidationError("as_type must be either 'listitems' or 'objects'.")

        scenarios = self.project.list_scenarios(as_type=as_type)
        return {
            "project_key": self.project.project_key,
            "as_type": as_type,
            "scenarios": [_normalize_scenario_entry(item) for item in scenarios],
        }

    def get(self, scenario_id: str) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        settings_obj = scenario.get_settings()
        settings: dict[str, Any] | None = None
        if hasattr(settings_obj, "get_raw"):
            settings = settings_obj.get_raw()

        status = scenario.get_status() if hasattr(scenario, "get_status") else None
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "settings": settings,
            "status": status,
        }

    def settings(self, scenario_id: str) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        settings_obj = scenario.get_settings()
        if not hasattr(settings_obj, "get_raw"):
            raise ValidationError(f"Scenario '{scenario_id}' settings do not expose get_raw().")
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "settings": settings_obj.get_raw(),
        }

    def status(self, scenario_id: str) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "status": scenario.get_status(),
        }

    def run(
        self,
        scenario_id: str,
        *,
        params: dict[str, Any] | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "run"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose run().")
        preview = {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "run_id": None,
            "changed": True,
            "dry_run": dry_run,
            "params": params,
        }
        if dry_run:
            preview["next_step"] = "Re-run with --apply to execute the scenario."
            return preview

        run = scenario.run(params=params or {})
        info = run.get_info() if hasattr(run, "get_info") else {"scenario": scenario_id}
        return {
            **preview,
            "applied": True,
            "dry_run": False,
            "run_id": info.get("runId"),
            "run": info,
        }

    def run_and_wait(
        self,
        scenario_id: str,
        *,
        params: dict[str, Any] | None = None,
        no_fail: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "run_and_wait"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose run_and_wait().")
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "scenario_id": scenario_id,
                "run_id": None,
                "changed": True,
                "dry_run": True,
                "next_step": "Re-run with --apply to execute the scenario and wait.",
            }
        run = scenario.run_and_wait(params=params or {}, no_fail=no_fail)
        summary = summarize_run(run)
        summary.setdefault("project_key", self.project.project_key)
        summary.setdefault("scenario_id", scenario_id)
        summary["changed"] = True
        summary["dry_run"] = False
        summary["applied"] = True
        return summary

    def last_runs(
        self,
        scenario_id: str,
        *,
        limit: int = 10,
        only_finished_runs: bool = False,
    ) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "get_last_runs"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose get_last_runs().")
        runs = scenario.get_last_runs(limit=limit, only_finished_runs=only_finished_runs)
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "limit": limit,
            "only_finished_runs": only_finished_runs,
            "runs": [_scenario_run_summary(run) for run in list(runs or [])],
        }

    def last_finished_run(self, scenario_id: str) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "get_last_finished_run"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose get_last_finished_run().")
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "run": _scenario_run_summary(scenario.get_last_finished_run()),
        }

    def last_successful_run(self, scenario_id: str) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "get_last_successful_run"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose get_last_successful_run().")
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "run": _scenario_run_summary(scenario.get_last_successful_run()),
        }

    def current_run(self, scenario_id: str) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "get_current_run"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose get_current_run().")
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "run": _scenario_run_summary(scenario.get_current_run()),
        }

    def get_run(self, scenario_id: str, run_id: str) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "get_run"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose get_run().")
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "run_id": run_id,
            "run": _scenario_run_summary(scenario.get_run(run_id)),
        }

    def average_duration(self, scenario_id: str, *, limit: int = 3) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        if not hasattr(scenario, "get_average_duration"):
            raise ValidationError(f"Scenario '{scenario_id}' does not expose get_average_duration().")
        return {
            "project_key": self.project.project_key,
            "scenario_id": scenario_id,
            "limit": limit,
            "average_duration": scenario.get_average_duration(limit=limit),
        }

    def create(
        self,
        scenario_name: str,
        scenario_type: str,
        *,
        definition: dict[str, Any] | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "scenario_name": scenario_name,
            "type": scenario_type,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result

        if not hasattr(self.project, "create_scenario"):
            raise ValidationError("The connected DSS client does not expose create_scenario().")
        scenario = self.project.create_scenario(scenario_name, scenario_type, definition=definition)
        return {
            **result,
            "applied": True,
            "created_scenario_id": getattr(scenario, "id", scenario_name),
        }


def summarize_run(run: Any) -> dict[str, Any]:
    """Create a stable summary from a DSS scenario run handle."""
    return _scenario_run_summary(run)


def _scenario_run_summary(run: Any) -> dict[str, Any]:
    """Convert a DSS run handle into an execution summary."""
    if run is None:
        return {
            "project_key": None,
            "scenario_id": None,
            "run_id": None,
            "outcome": None,
            "start": None,
            "end": None,
            "failing_steps": [],
            "raw": {},
        }

    info = run.get_info() if hasattr(run, "get_info") else getattr(run, "run", {})
    details = run.get_details() if hasattr(run, "get_details") else {}
    failures: list[dict[str, Any]] = []
    for step in details.get("stepRuns", []):
        outcome = _step_attribute(step, "outcome")
        if outcome is None:
            result = _step_attribute(step, "result")
            if isinstance(result, dict):
                outcome = result.get("outcome")
        if outcome == "FAILED":
            failures.append(
                {
                    "step_id": _step_attribute(step, "stepId") or _step_attribute(step, "step_id"),
                    "outcome": outcome,
                    "result": _step_attribute(step, "result"),
                }
            )

    raw_scenario = info.get("scenario", {})
    return {
        "project_key": raw_scenario.get("projectKey"),
        "scenario_id": raw_scenario.get("id"),
        "run_id": info.get("runId"),
        "outcome": info.get("result", {}).get("outcome"),
        "start": info.get("start"),
        "end": info.get("end"),
        "failing_steps": failures,
        "raw": info,
    }


def _step_attribute(step: Any, key: str) -> Any:
    if isinstance(step, dict):
        return step.get(key)
    if hasattr(step, key):
        return getattr(step, key)
    if key == "result" and hasattr(step, "get"):
        try:
            return step.get("result")  # type: ignore[no-any-return]
        except Exception:
            return None
    return None


def _normalize_scenario_entry(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return {
            "id": str(item.get("id") or item.get("scenarioId") or ""),
            "name": item.get("name") or item.get("id"),
            "project_key": item.get("projectKey") or item.get("project_key"),
            "type": item.get("type"),
        }

    return {
        "id": _scenario_attr(item, "id") or _scenario_attr(item, "name") or "",
        "name": _scenario_attr(item, "name") or _scenario_attr(item, "id"),
        "project_key": _scenario_attr(item, "projectKey") or _scenario_attr(item, "project_key"),
        "type": _scenario_attr(item, "type") or _scenario_attr(item, "scenario_type"),
    }


def _scenario_attr(item: object, name: str) -> str | None:
    value = getattr(item, name, None)
    if value is None:
        return None
    return str(value)
