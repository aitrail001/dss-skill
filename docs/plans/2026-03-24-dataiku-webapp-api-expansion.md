# Dataiku Webapp API Expansion Plan (TDD)

## Design Summary

Goal: cover documented webapp APIs in the Dataiku Python guide (`dataikuapi.dss.project.DSSProject` and `dataikuapi.dss.webapp`) without relying on undocumented endpoints for normal workflows.

- Confirmed supported public operations from the guide:
  - `DSSProject.list_webapps(as_type=...)`
  - `DSSProject.get_webapp(webapp_id)`
  - `DSSWebAppListItem` (returned for `as_type='listitems'`)
  - `DSSWebAppListItem.to_webapp()` for object conversion
  - `DSSWebApp.get_state()`
  - `DSSWebApp.get_settings()`
  - `DSSWebApp.start_or_restart_backend()`
  - `DSSWebApp.stop_backend()`
  - `DSSWebApp.get_backend_client()`
    - `DSSWebAppBackendClient.base_url`
    - `DSSWebAppBackendClient.session`
    - `DSSWebAppBackendClient.url_for_path(path)`
  - `DSSWebAppSettings.get_raw()`/`save()`
  - `DSSWebAppBackendState` returned by `get_state()`
- Existing project supports smoke testing through backend requests via `get_backend_client().session` and `url_for_path`.
- Webapp creation remains best-effort in `create()` with explicit feature flag behavior because a first-class creation method is not documented for generic webapp objects.

## Planned Changes

1. Service-level coverage
  - `src/dku_skill/services/webapps.py`
    - keep `list`, `get`
    - add `list(as_type=...)` validation
    - add `get_state`, `get_backend_client`
    - add `stop`
    - keep `restart` with optional wait
    - keep `patch` behavior with raw merge and non-destructive dry-run
    - harden `smoke` for missing session/url helper

2. CLI coverage
  - `src/dku_skill/cli.py`
    - add `webapp state`, `webapp backend`, `webapp stop`
    - expose `--as-type` for list
    - add restart/stop `--no-wait`

3. Unit tests
  - `tests/unit/test_services.py`
    - add coverage for:
      - state retrieval
      - backend client introspection
      - restart wait flags
      - stop dry-run safety
      - list `as_type` validation

4. Integration sanity
  - `tests/integration/test_live_dss_features.py`
    - include state and backend-client assertions in the existing webapp test.

## Validation

Execute unit tests first, then local integration scaffolds only.

- `PYTHONPATH=src .venv/bin/pytest tests/unit`
- `DKU_LIVE_DSS=1 DKU_DSS_ALLOW_MUTATIONS=1 DKU_DSS_ALLOW_RUNS=1 PYTHONPATH=src .venv/bin/pytest -m "integration and e2e" tests/integration/test_live_dss_features.py -k webapp_get_patch_restart_smoke`

## Assumptions / gaps

- Smoke testing assumes backend client exposes `session` and a reachable URL path.
- Stop/restart semantics (non-blocking) may vary by DSS version; tests keep `wait` optional to avoid brittle behavior.
