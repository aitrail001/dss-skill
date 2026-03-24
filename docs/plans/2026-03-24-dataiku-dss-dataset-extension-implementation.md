# Dataiku DSS Dataset Extension - Implementation Plan

> **For Codex:** REQUIRED SUB-SKILL: implement task-by-task.

## Goal

Add a typed, test-driven dataset service and CLI surface while preserving existing guardrails (explicit project selection, dry-run, diff previews).

## Architecture

Implement dataset operations as `src/dku_skill/services/datasets.py` and expose handlers from `src/dku_skill/cli.py`. Keep client construction unchanged in `client.py` and reuse existing mockable service pattern.

## Tech Stack

- Python 3.13
- `dataiku-api-client`
- `pytest`
- Typed helpers in `src/dku_skill/diffing.py` and `src/dku_skill/patching.py`

---

## Task 1: Add dataset service unit tests (failing first)

### Files
- Add: `tests/unit/test_datasets_service.py`

### Step 1: Write tests

- test `DatasetsService.list` accepts `as_type` and raises on invalid values.
- test `DatasetsService.get` returns dataset metadata/settings snapshot.
- test `DatasetsService.patch_settings` reads raw settings, computes diff, and skips save on dry-run.
- test `DatasetsService.set_schema` and `set_metadata` no-ops on dry-run.
- test `DatasetsService.build` returns run payload and supports `partitions` + `wait` + `no_fail`.
- test delete returns preview and can apply when `drop_data` set.

### Step 2: Run tests (expected fail)

```bash
PYTHONPATH=src .venv/bin/pytest tests/unit/test_datasets_service.py -q
```

### Step 3: Implement service

- Add `src/dku_skill/services/datasets.py` with:
  - `list`, `get`, `get_settings`, `patch_settings`, `schema`, `metadata`, `build`, `create`, `create_managed`, `delete`.
  - typed return dicts and dry-run behavior consistent with existing services.

### Step 4: Run tests again

```bash
PYTHONPATH=src .venv/bin/pytest tests/unit/test_datasets_service.py -q
```

## Task 2: Register service and add CLI command scaffold

### Files
- Modify: `src/dku_skill/services/__init__.py`
- Modify: `src/dku_skill/cli.py`
- Add: unit tests for CLI arg routing in `tests/unit/test_cli_datasets.py` (or inline in service test module)

### Step 1: Service registration

- export `DatasetsService` in `services/__init__.py`.
- add `dataset` parser block in `cli.py` with subcommands:
  - `list`
  - `get`
  - `settings patch`
  - `schema get` / `schema set`
  - `metadata get` / `metadata set`
  - `build`
  - `delete`
  - `create-managed`

### Step 2: Write routing tests (expected fail)

- execute with `argparse` handlers to ensure each command resolves and passes args.

### Step 3: Implement handler functions

- wire each parser command to corresponding `DatasetsService` methods.
- respect existing `--apply` and helper JSON input flags.

### Step 4: Run tests

```bash
PYTHONPATH=src .venv/bin/pytest tests/unit -q
```

## Task 3: Add integration test coverage

### Files
- Modify: `tests/integration/test_live_dss_features.py`

### Step 1: Add helper selectors

- add dataset selector env helpers (eg. `DKU_DSS_TEST_DATASET`) and non-invasive patch helper.

### Step 2: Add dataset tests (safe defaults)

- `list` smoke test for available datasets.
- `get` and `patch` dry-run assertion on target dataset.
- `metadata/schema` optional non-mutating path and optional apply path when mutation is enabled.
- `build` optional execution when `DKU_DSS_ALLOW_RUNS=1` and dataset exists.

### Step 3: Run integration suite (or targeted)

```bash
DKU_LIVE_DSS=1 PYTHONPATH=src .venv/bin/pytest -m integration tests/integration/test_live_dss_features.py -k dataset -q
```

## Task 4: Documentation and UX touch-ups

### Files
- Modify: `README.md`

### Step 1: Add dataset command examples

- include one `dku-skill dataset get`, `dataset settings patch`, and `dataset build` command.

### Step 2: Run local verification

```bash
PYTHONPATH=src .venv/bin/pytest tests/unit -q
```
