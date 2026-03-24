# Scenarios

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/scenarios.html
  - https://developer.dataiku.com/latest/concepts-and-examples/scenarios.html
  - https://developer.dataiku.com/latest/api-reference/python/projects.html

## Scenario surface in this repo

- Entry point is `project.list_scenarios(as_type='listitems'|'objects')` and `project.get_scenario(scenario_id)`.
- This repo's CLI currently exposes:
  - `dku-skill scenario run-and-wait --project <KEY> --scenario <ID>`.
- For richer workflow planning, create scenarios only through documented project APIs:
  - `project.create_scenario(scenario_name, type, definition=None)`.
- Scenario types are documented as `step_based` and `custom_python`.

## APIs to use (documented)

- Read/query:
  - `project.list_scenarios(as_type='listitems'|'objects')`
  - `project.get_scenario(scenario_id)`
  - `scenario.get_settings()`
  - `scenario.get_status()`
- Update settings safely:
  - `settings.get_raw()` (snapshot)
  - `settings.save()` (write back only after diff)
- Execute:
  - `scenario.run(params=None)`
  - `scenario.run_and_wait(params=None, no_fail=False)`
- Inspect runs:
  - `scenario.get_status()`
  - `scenario.get_last_runs(limit=10, only_finished_runs=False)`
  - `scenario.get_last_finished_run()`
  - `scenario.get_last_successful_run()`
  - `scenario.get_current_run()`
  - `scenario.get_run(run_id)`
  - `scenario.get_average_duration(limit=3)`
  - `DSSScenarioRun.get_info()`
  - `DSSScenarioRun.get_details()`

## Recommended skill workflow

- Resolve target project from `config/dss.toml` first.
- Resolve scenario explicitly from:
  - `--scenario`, or
  - `defaults.scenario_id` from config.
- Dry-run first for setting updates and avoid mutating unknown scenarios.
- Prefer run checks over manual spot-checks:
  - after recipe/library changes, run `dku-skill scenario run-and-wait` on the dependency-coverage scenario.
- Capture run output and report:
  - `project_key`, `scenario_id`, `run_id`, `outcome`, and step-level failures when available.

## What to avoid

- Do not mutate a first-available scenario without explicit selector.
- Do not run scenarios in unknown/prod projects unless override flags are explicit.
- Do not rely on trigger-side behavior for deterministic smoke tests; keep acceptance checks explicit and parameterized.
