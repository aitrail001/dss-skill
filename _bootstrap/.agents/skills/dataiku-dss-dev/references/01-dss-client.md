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

## Repo rules

- Build the DSS client in one place only: `src/dku_skill/client.py`.
- Read connection settings from `config/dss.toml` with env overrides.
- Only allow insecure TLS when explicitly enabled in config.
- Prefer project-level API keys.

