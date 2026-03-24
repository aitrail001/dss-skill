# Dataiku DSS Dataset Operations Extension

> **Scope**: Add first-class dataset operations to the existing `dku_skill` wrapper and Codex workflow.

## 1) Goal

Enable the skill to read and manage DSS datasets through documented `dataikuapi` methods using the same safety model as recipes/webapps/agents.

- Explicit project targeting via existing config logic.
- Read-before-write on listing/details and raw settings.
- Dry-run previews with unified diff before any dataset mutation.
- API-first mutation paths using `dataset.get_settings().get_raw() -> deep-merge -> save()`.
- No undocumented HTTP endpoints.

## 2) User scenarios

- Inspect project datasets and discover build/test candidates.
- Read/update dataset settings and metadata safely.
- Update schema for managed test datasets.
- Run dataset builds with controlled wait/no-fail flags.
- Run lightweight create/cleanup loops in non-production tests.

## 3) API model (documented methods only)

Project-level API:

- `project.list_datasets(as_type='listitems', include_shared=False, tags=None)`
- `project.get_dataset(name)`
- `project.create_dataset(name, type, params=None, formatType=None, formatParams=None)`
- `project.create_upload_dataset(name, connection=None)`
- `project.create_filesystem_dataset(name, connection, path_in_connection)`
- `project.create_fslike_dataset(name, dataset_type, connection, path_in_connection, extra_params=None)`
- `project.create_sql_table_dataset(name, type, connection, table, schema, catalog=None)`
- `project.create_s3_dataset(name, connection, path_in_connection, bucket=None)`
- `project.create_gcs_dataset(name, connection, path_in_connection, bucket=None)`
- `project.create_azure_blob_dataset(name, connection, path_in_connection, container=None)`
- `project.new_managed_dataset(name)` and `builder.with_store_into(...)`, `builder.with_copy_partitioning_from(...)`, `builder.create()`

Dataset-level API:

- `dataset.get_settings()` and `settings.get_raw()` / `settings.save()`
- `dataset.get_schema()` / `dataset.set_schema(schema)`
- `dataset.get_metadata()` / `dataset.set_metadata(metadata)`
- `dataset.build(job_type='NON_RECURSIVE_FORCED_BUILD', partitions=None, wait=True, no_fail=False)`
- `dataset.delete(drop_data=False)`

## 4) Data model and implementation boundaries

Add:

- `src/dku_skill/services/datasets.py` for core dataset service.
- `src/dku_skill/services/__init__.py` export.
- CLI surface under `dku_skill.cli`:
  - `dku-skill dataset list`
  - `dku-skill dataset get`
  - `dku-skill dataset settings patch`
  - `dku-skill dataset create-managed`
  - `dku-skill dataset schema get|set`
  - `dku-skill dataset metadata get|set`
  - `dku-skill dataset build`
  - `dku-skill dataset delete`

Keep handlers and service construction in one place (`_load_project`) and reuse existing dry-run helpers.

## 5) Safety and failure modes

- `dataset create` and `dataset patch/delete/build` require explicit command intent and can be skipped safely in `--dry-run`.
- Mutation handlers must return `changed` and `diff` previews where applicable.
- If APIs are unavailable in a given DSS version/client, raise `ValidationError` with actionable messages.
- Build failures should return structured status payloads from the run object and not hide low-level causes.

## 6) Test plan

Unit:

- list/read/listitems/objects validation
- settings patch read-before-write and dry-run no mutation
- schema and metadata set/delete/build wrappers with mocked run/build objects

Live integration (marker scoped):

- Read dataset list.
- Patch dataset settings in dry-run.
- Optionally set metadata/schema in mutating mode when allowed.
- Run dataset build when run flags are enabled.

## 7) Completion criteria

- `dku-skill dataset ...` commands work in dry-run and apply modes.
- All unit tests pass without DSS access.
- Existing integration scaffold adds dataset markers for optional live execution.
