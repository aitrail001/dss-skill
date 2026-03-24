# Test Strategy

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/concepts-and-examples/scenarios.html
  - https://developer.dataiku.com/latest/tutorials/devtools/pycharm-plugin/index.html
  - https://playwright.dev/python/docs/test-runners
  - https://playwright.dev/python/docs/api-testing

## Test order

1. Local unit tests for config, diffing, patching, and service logic.
2. DSS integration tests against a dev/test project.
3. API-first E2E checks:
   - recipes via direct run or scenario
   - webapps via API path first (`GET`/`POST` through `/web-apps-backends/<project>/<webapp>/<route>`, commonly `/query` for agent apps), then optional browser checks
   - agents via API query
   - tools via direct `tool.run(...)`
   - LLM Mesh smoke via short `agent query` prompts before non-dry-run model/tool updates
   - agent lifecycle (status/wake/shutdown) only in dry-run unless explicitly enabled
4. Optional browser E2E with Playwright only when UI behavior matters.

## Practical rules

- Do not block backend verification on browser automation.
- Keep live DSS tests opt-in and explicit.
- Prefer scenarios for repeatable remote acceptance checks.
- Record rollback guidance when remote writes are applied.
- Keep command output machine-friendly: include `diff`, `changed`, `operation_mode`, and `rollback` for every mutation.

## Recommended local command checks

- `PYTHONPATH=src pytest tests/unit`
- `PYTHONPATH=src pytest -m integration tests/integration` (requires `DKU_LIVE_DSS=1`)
- `PYTHONPATH=src pytest -m e2e tests/e2e` (requires explicit `DKU_LIVE_DSS=1` and approved mutation flags)

## Scenario workflow

- Use scenario checks when a change affects dependency chains:
  - `dku-skill scenario run-and-wait --project <KEY> --scenario <ID> --params-json '{...}'`
- Always run scenarios with an explicit scenario target:
  - `--scenario` on the CLI, or
  - `defaults.scenario_id` in config.
- Treat `run-and-wait` output as the acceptance artifact:
  - verify `project_key`, `scenario_id`, `run_id`, `outcome`, and `failing_steps`.

## Local summary

- The skill test strategy is layered:
  - local unit checks for deterministic logic,
  - integration smoke for config/auth and selected DSS APIs,
  - API-first E2E checks for recipes/scenarios/webapps/agents/tools/LLM-mesh,
  - optional browser E2E only when UI is the acceptance surface.
- Default validation preference is to avoid browser dependency when API contract checks are enough.
- Integration test execution should honor `DKU_LIVE_DSS` and mutation gating flags.

## Offline execution mode

- You can still run local unit/integration preparation planning offline and generate expected outcomes from local references.
- Offline mode should not block by docs; use this as the gate to decide what to execute online.
- Avoid launching Playwright unless this explicit test stage is requested.

## Internet refresh policy

- When to fetch:
  - New failure modes appear in CI/live tests that appear due to runtime contract changes.
- Why fetch:
  - Keeps acceptance expectations synchronized with the latest DSS behavior and official testing guidance.
- How:
  - Re-check API docs and tutorials tied to failing areas, then update this strategy file.
  - Record in PR/check notes: updated test order, markers used, and changed smoke endpoints.
