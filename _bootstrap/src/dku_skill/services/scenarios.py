"""Scenario helpers."""

from __future__ import annotations

from typing import Any


class ScenariosService:
    """Run scenarios and return compact summaries."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def run_and_wait(
        self,
        scenario_id: str,
        *,
        params: dict[str, Any] | None = None,
        no_fail: bool = False,
    ) -> dict[str, Any]:
        scenario = self.project.get_scenario(scenario_id)
        run = scenario.run_and_wait(params=params or {}, no_fail=no_fail)
        return summarize_run(run)


def summarize_run(run: Any) -> dict[str, Any]:
    """Create a stable summary from a DSS scenario run handle."""
    info = run.get_info() if hasattr(run, "get_info") else getattr(run, "run", {})
    details = run.get_details() if hasattr(run, "get_details") else {}
    failures: list[dict[str, Any]] = []
    for step in details.get("stepRuns", []):
        outcome = getattr(step, "outcome", None)
        if outcome == "FAILED":
            failures.append(
                {
                    "step_id": step.get("stepId"),
                    "outcome": outcome,
                    "result": step.get("result"),
                }
            )
    return {
        "project_key": info.get("scenario", {}).get("projectKey"),
        "scenario_id": info.get("scenario", {}).get("id"),
        "run_id": info.get("runId"),
        "outcome": info.get("result", {}).get("outcome"),
        "start": info.get("start"),
        "end": info.get("end"),
        "failing_steps": failures,
        "raw": info,
    }

