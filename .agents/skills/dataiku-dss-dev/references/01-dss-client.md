# DSS Client

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/getting-started/dataiku-python-apis/index.html
  - https://developer.dataiku.com/latest/api-reference/python/projects.html

## Required client entry points

- `dataikuapi.DSSClient(host, api_key, no_check_certificate=False, client_certificate=None, ...)`
- `client.list_project_keys()`
- `client.list_projects()`
- `client.get_project(project_key)`
- Favor `client.get_project` before any object-scoped operations to enforce concept-level project boundaries.

## Local summary

- DSS connection and project resolution are centralized in `src/dku_skill/client.py`.
- `config/dss.toml` is the preferred source, with environment overrides for non-committed settings.
- All project-bound operations in the repo should resolve through a single shared project-scoped client instance.

## Offline execution mode

- Offline use includes validating target resolution, command shape, safe mutation workflow, and error handling behavior already implemented in this skill.
- You can generate run plans and dry-runs from local references without fetching external docs.
- Network access is only required to connect to a DSS instance or refresh method knowledge.

## Internet refresh policy

- When to fetch:
  - `dataikuapi.DSSClient` initialization behavior changes across client version changes.
  - `client.get_project` or auth/key handling fails in integration tests.
- Why fetch:
  - Prevent misconfigured security defaults (e.g., TLS/insecure flag behavior).
- How:
  - Check official Python client entry-point docs and the API reference, then update `01-dss-client.md` and `_bootstrap` or runtime summary notes.
  - Run `ruff check src tests` and relevant unit tests after code updates.

## Safe connection policy

- Build the client in one place (`src/dku_skill/client.py`) and reuse it across services.
- Prefer repository config over environment and document fallback behavior.
- Set `DSSClient(..., no_check_certificate=True)` only when `dss.insecure_tls` is explicitly true.
- Prefer project-level API keys for least-privileged access.

## Repo rules

- Build the DSS client in one place only: `src/dku_skill/client.py`.
- Read connection settings from `config/dss.toml` with env overrides.
- Only allow insecure TLS when explicitly enabled in config.
- Prefer project-level API keys.
