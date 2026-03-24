# Plugins

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/plugins.html#gsc.tab=0
  - https://developer.dataiku.com/latest/concepts-and-examples/plugins.html#gsc.tab=0
  - https://doc.dataiku.com/dss/latest/plugins/index.html

## Plugin APIs to implement in this repo

- `dataikuapi.DSSClient.get_client(...)` and `dataikuapi.DSSClient.get_plugin?` style discovery via `list_plugins()` / `get_plugin(plugin_id)` for bootstrap compatibility.
- `client.list_plugins()`
- `client.get_plugin(plugin_id)`
- `client.install_plugin_from_store(plugin_id)`
- `client.install_plugin_from_git(repository_url, checkout="master", subpath=None)`
- `client.start_install_plugin_from_archive(fp)` with fallback to `client.install_plugin_from_archive(fp)` when needed
- `plugin.get_settings().get_raw()`
- `plugin.get_settings().save()`
- `plugin.get_project_settings(project_key)`
- `plugin.get_project_settings(project_key).get_raw()`
- `plugin.list_usages(project_key=None)`
- `plugin.set_code_env() / plugin.update_code_env()`
- `plugin.create_code_env(python_interpreter=None, conda=False)`
- `plugin.update_from_store()`
- `plugin.update_from_git(repository_url, checkout="master", subpath=None)`
- `plugin.update_from_zip(fp)`
- `plugin.list_files()`
- `plugin.get_file(path)`
- `plugin.put_file(path, fp)`
- `plugin.rename_file(path, new_name)`
- `plugin.move_file(path, new_path)`
- `plugin.delete(force=False)`

## Command mapping added for this repo

- `dku-skill plugin list`
- `dku-skill plugin get --plugin-id ...`
- `dku-skill plugin install-store --plugin-id ...`
- `dku-skill plugin install-git --repository-url ...`
- `dku-skill plugin install-archive --archive-file ...`
- `dku-skill plugin settings get --plugin-id ...`
- `dku-skill plugin settings patch --plugin-id ... --patch-json ...`
- `dku-skill plugin project-settings get --plugin-id ...`
- `dku-skill plugin project-settings patch --plugin-id ... --project-key ... --patch-json ...`
- `dku-skill plugin usages --plugin-id ...`
- `dku-skill plugin files list|get|put|rename|move --plugin-id ...`
- `dku-skill plugin code-env set|create|update ...`
- `dku-skill plugin update store|git|zip`

## Plugin-safe workflow

- Prefer read-only discovery before each plugin write.
- Use dry-run on all mutating commands by default.
- Favor `get -> patch -> save` patterns for settings objects.
- Track file edits as text in UTF-8 and validate patch effects before apply.
- Prefer project-safe and explicit plugin-id targets; avoid wildcard/guessing behavior.
- Keep installation actions behind explicit `--apply` and project governance approvals.

## Local summary

- Plugin support is implemented to match the same constraints as recipes/webapps/agents:
  - explicit mutation planning,
  - diff-oriented workflow, and
  - clear rollback path in command output.
- Archive install uses stream-backed file handles and supports both async-capable and fallback sync paths.

## Offline execution mode

- This file is enough for routine planning: command mapping, guardrails, and payload-shape assumptions.
- For local work you can still prepare:
  - plugin install strategy (store/git/archive),
  - settings patch preview and diff expectations,
  - lifecycle actions (`delete`, `code-env` updates).
- No live calls are required for offline planning or for editing this reference.

## Internet refresh policy

- Fetch new information when:
  - `plugins` docs pages change,
  - integration or unit tests report API contract drift,
  - live execution returns missing method/attribute errors.
- Fetch to update method signatures, lifecycle behavior, and installation options before enabling additional plugin actions.
