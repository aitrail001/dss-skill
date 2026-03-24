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
4. Optional browser E2E with Playwright only when UI behavior matters.

## Practical rules

- Do not block backend verification on browser automation.
- Keep live DSS tests opt-in and explicit.
- Prefer scenarios for repeatable remote acceptance checks.
- Record rollback guidance when remote writes are applied.

## Scenario workflow

- Use scenario checks when a change affects dependency chains:
  - `dku-skill scenario run-and-wait --project <KEY> --scenario <ID> --params-json '{...}'`
- Always run scenarios with an explicit scenario target:
  - `--scenario` on the CLI, or
  - `defaults.scenario_id` in config.
- Treat `run-and-wait` output as the acceptance artifact:
  - verify `project_key`, `scenario_id`, `run_id`, `outcome`, and `failing_steps`.
