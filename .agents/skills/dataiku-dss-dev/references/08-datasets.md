# Datasets

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/concepts-and-examples/datasets/index.html
  - https://developer.dataiku.com/latest/concepts-and-examples/datasets/datasets-other.html
  - https://developer.dataiku.com/latest/api-reference/python/projects.html
  - https://developer.dataiku.com/latest/api-reference/python/datasets.html

## What to use

- `dataikuapi.DSSProject` handles dataset discovery and creation.
- `dataikuapi.dss.dataset.DSSDataset` handles dataset-specific changes.
- For dataset data-plane operations, use the dedicated Dataiku APIs, not raw REST calls.

## API methods in this repo scope

Project-level:

- `project.list_datasets(as_type='listitems', include_shared=False, tags=None)`
- `project.get_dataset(dataset_name)`
- `project.create_dataset(dataset_name, type, params=None, formatType=None, formatParams=None)`
- `project.create_upload_dataset(dataset_name, connection=None)`
- `project.create_filesystem_dataset(dataset_name, connection, path_in_connection)`
- `project.create_fslike_dataset(dataset_name, dataset_type, connection, path_in_connection, extra_params=None)`
- `project.create_sql_table_dataset(dataset_name, type, connection, table, schema, catalog=None)`
- `project.create_s3_dataset(dataset_name, connection, path_in_connection, bucket=None)`
- `project.create_gcs_dataset(dataset_name, connection, path_in_connection, bucket=None)`
- `project.create_azure_blob_dataset(dataset_name, connection, path_in_connection, container=None)`
- `project.new_managed_dataset(dataset_name)`

Managed dataset builder:

- `builder.with_store_into(connection, type_option_id=None, format_option_id=None)`
- `builder.with_copy_partitioning_from(dataset_ref, object_type='DATASET')`
- `builder.create(overwrite=False)`

Dataset-level:

- `dataset.get_settings()`
- `settings.get_raw()` / `settings.save()`
- `dataset.get_schema()` / `dataset.set_schema(schema)`
- `dataset.get_metadata()` / `dataset.set_metadata(metadata)`
- `dataset.get_definition()` / `dataset.set_definition(definition)` (deprecated; prefer get/set settings)
- `dataset.delete(drop_data=False)`
- `dataset.build(job_type='NON_RECURSIVE_FORCED_BUILD', partitions=None, wait=True, no_fail=False)`
- `dataset.copy_to(target, sync_schema=True, write_mode='OVERWRITE')`
- `dataset.clear(partitions=None)`
- `dataset.uploaded_add_file(fp, filename)`

## Safety workflow for dataset work

- Always identify the target project explicitly.
- Prefer `include_shared=False` on discovery unless cross-project sharing is intentionally part of the task.
- Prefer read-only checks (`exists`, `list`, `get_schema`, `get_metadata`, `get_settings`) before mutation.
- For dataset create/update, keep diff-first mode:
  - retrieve current settings payload
  - compute and review changes
  - apply through patch-like updates when possible
  - run `dku-skill recipe` or `dku-skill scenario run-and-wait` on impacted datasets after config changes
- For schema or partition changes on production-like assets, run narrow validation jobs first (targeted `partitions`) before full builds.

## Practical notes from docs

- `dataiku` (core package) and `dataikuapi` are different: this skill focuses on `dataikuapi` objects for remote metadata/code operations.
- Managed datasets are DSS-owned and generally safer for test/CI assets.
- External datasets can be connection-bound; validate permissions and connection settings before mutation.
- `autodetect_settings()` is documented for initializing schema/format after creation for external file/SQL datasets.

## Local summary

- Dataset APIs are included for future roadmap coverage and for dependency-aware validation around recipe flow.
- This skill currently favors library/recipe/webapp/agent workflows and documents dataset methods for safe planning and possible extension.
- Any dataset change should stay project-explicit and diff-first to avoid silent dependency effects.

## Offline execution mode

- Offline reference use supports:
  - validating supported dataset method names,
  - deciding whether a workflow should touch datasets or avoid mutation,
  - and preparing safe payload strategies for future implementation.
- No external docs are needed for everyday dry-run planning when dataset APIs are already known.

## Internet refresh policy

- When to fetch:
  - Dataset APIs gain new creation or schema methods, or existing behavior changes.
- Why fetch:
  - Dataset operations are tightly coupled to connections and can vary by DSS release.
- How:
  - Sync from dataset API references and update this file before implementing new dataset mutating commands.
