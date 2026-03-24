# Live DSS Integration/e2E Tests

These tests target a dedicated DSS dev/test project and require `config/dss.toml` locally.

## Enable live mode

```bash
DKU_LIVE_DSS=1 PYTHONPATH=src .venv/bin/pytest -m "integration and e2e" tests/integration
```

## Optional mutation and run controls

- Read-only mode (default): do not set mutation flags.
- `DKU_DSS_ALLOW_MUTATIONS=1` enables write-style operations (library, recipe, webapp, agent, tool, dataset).
- `DKU_DSS_ALLOW_RUNS=1` enables run-style operations (scenario run, recipe run, tool run) when mutations are enabled.
- `DKU_DSS_ALLOW_AGENT_QUERY=1` runs the agent LLM smoke query check.
- `DKU_DSS_TEST_LIBRARY_PATH`, `DKU_DSS_TEST_DATASET`, `DKU_DSS_TEST_RECIPE`, `DKU_DSS_TEST_WEBAPP`, `DKU_DSS_TEST_AGENT`, and `DKU_DSS_TEST_TOOL`
  must be set to avoid implicit asset discovery in the suite.

Example conservative run:

```bash
DKU_LIVE_DSS=1 \
DKU_DSS_ALLOW_MUTATIONS=1 \
DKU_DSS_ALLOW_RUNS=1 \
PYTHONPATH=src .venv/bin/pytest -m "integration and e2e" tests/integration
```

Example targeted with explicit asset IDs:
```bash
DKU_LIVE_DSS=1 \
DKU_DSS_TEST_PROJECT_KEY=DSS_SKILLS_DEV \
DKU_DSS_TEST_LIBRARY_PATH=/src/README.md \
DKU_DSS_TEST_RECIPE=my_python_recipe \
DKU_DSS_TEST_DATASET=my_dataset \
DKU_DSS_TEST_WEBAPP=my_webapp \
DKU_DSS_TEST_SCENARIO=my_scenario \
DKU_DSS_TEST_AGENT=my_agent \
DKU_DSS_TEST_TOOL=my_tool \
PYTHONPATH=src .venv/bin/pytest -m "integration and e2e" tests/integration
```

Expected preconditions:
- `config/dss.toml` exists locally and is not committed.
- The configured API key can access the target project.
- The target project is intended for safe integration mutation.
