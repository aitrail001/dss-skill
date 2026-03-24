# Dataiku Plugin API Extension Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

## Goal
Add a safe, documented plugin workflow to `dku-skill` that can discover, install, configure, and use Dataiku DSS plugins from code while preserving strict dry-run behavior.

## Architecture
All `DSSClient`/plugin calls stay inside `src/dku_skill/services/plugins.py`, and `cli.py` only performs argument parsing + service orchestration.
Each mutating command returns a clear change preview and only executes on `--apply`.

## Tech Stack
- Python 3.13
- `dataiku-api-client` public API methods
- `pytest` unit tests + existing live integration scaffolding

## Stage 1: Plugin API mapping and docs references

### Task 1: Capture plugin docs and local reference

**Files:**
- Create: `docs/plans/2026-03-24-dataiku-plugin-api-extension-plan.md`
- Create: `.agents/skills/dataiku-dss-dev/references/11-plugins.md`
- Modify: `.agents/skills/dataiku-dss-dev/references/00-doc-index.md`

**Step 1: Write the plan entry for plugin methods**
- Record the intended plugin methods and offline-only guidance in the new reference and update component order in `00-doc-index.md`.

**Step 2: Run plan verification**
- Run: `python -m pytest tests/unit/test_reference_catalog.py -q`
- Expected: pass with the new reference format accepted.

## Stage 2: Add plugin service module

### Task 2: Add plugin service skeleton

**Files:**
- Create: `src/dku_skill/services/plugins.py`

**Step 1: Write failing tests (not yet implemented methods)
1. Add/extend unit tests for `PluginsService` methods to assert expected payload shapes and dry-run behavior.
2. Assert `ValidationError` for missing plugin id, unsupported methods, and dry-run semantics.

**Step 2: Run tests to make them fail**
- Run: `python -m pytest tests/unit/test_services.py -k plugin -q`
- Expected: failures for missing `plugins` module/methods.

**Step 3: Implement minimal plugin service**
- Add service methods for:
  - `list()`
  - `install_from_store(...)`
  - `install_from_archive(...)`
  - `install_from_git(...)`
  - `get(...)`
  - `get_settings(...)`
  - `patch_settings(...)`
  - `get_project_settings(...)`
  - `patch_project_settings(...)`
  - `list_usages(...)`
  - `code_env_create(...)`
  - `code_env_update(...)`
  - `set_code_env(...)`
  - `list_files(...)`
  - `get_file(...)`
  - `put_file(...)`
  - `rename_file(...)`
  - `move_file(...)`
  - `delete(...)`
  - `wait_for_future_if_available(...)` (helper)

**Step 4: Run test file**
- Run: `python -m pytest tests/unit/test_services.py -k plugin -q`
- Expected: green for plugin service tests.

**Step 5: Commit**
```bash
git add src/dku_skill/services/plugins.py tests/unit/test_services.py tests/unit/test_reference_catalog.py
git commit -m "feat: add plugin service scaffolding and methods"
```

## Stage 3: Wire CLI commands

### Task 3: Add plugin command group and handlers

**Files:**
- Modify: `src/dku_skill/services/__init__.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_cli.py`

**Step 1: Add parser and handlers (tests first)
1. Add `plugin` command group with required subcommands.
2. Add command path segment support for `plugin_command` in `_build_command_path`.
3. Update CLI unit tests for parser coverage.

**Step 2: Run tests to fail**
- Run: `python -m pytest tests/unit/test_cli.py -q`
- Expected: fail for missing parser/handler wiring.

**Step 3: Wire handlers and behavior**
- Add `PluginsService` import and command handlers.
- Reuse existing `--apply` and JSON/file input patterns.
- Ensure file uploads use file-backed handles in CLI.

**Step 4: Run tests again**
- Run: `python -m pytest tests/unit/test_cli.py tests/unit/test_services.py -q`
- Expected: pass.

**Step 5: Commit**
```bash
git add src/dku_skill/services/__init__.py src/dku_skill/cli.py tests/unit/test_cli.py

git commit -m "feat: wire plugin CLI command group"
```

## Stage 4: Documentation and usage surface updates

### Task 4: Update docs and prompts for plugin use

**Files:**
- Modify: `.agents/skills/dataiku-dss-dev/SKILL.md`
- Modify: `.agents/skills/dataiku-dss-dev/references/00-doc-index.md`
- Modify: `README.md`

**Step 1: Update workflow and tile order**
- Add plugin execution guidance, offline reference refresh trigger, and example plugin commands.

**Step 2: Run docs validation**
- Run: `python -m pytest tests/unit/test_reference_catalog.py tests/unit/test_cli.py -q`
- Expected: clean.

**Step 3: Commit**
```bash
git add .agents/skills/dataiku-dss-dev/SKILL.md .agents/skills/dataiku-dss-dev/references/00-doc-index.md .agents/skills/dataiku-dss-dev/references/11-plugins.md README.md

git commit -m "docs: add local plugin reference and command examples"
```

## Stage 5: Optional integration coverage

### Task 5: Add safe live plugin tests (optional)

**Files:**
- Modify: `tests/integration/test_live_dss_features.py`

**Step 1: Add guarded integration tests**
- Add plugin smoke tests for:
  - read list
  - inspect settings read/write preview
  - install/update no-op checks when not allowed
  - list/update usages
  - file read-only preview

**Step 2: Run tests with explicit env gate**
- Run: `DKU_LIVE_DSS=1 python -m pytest tests/integration/test_live_dss_features.py -k plugin -q`
- Expected: tests run and skip cleanly if no test plugin/env.

**Step 3: Commit**
```bash
git add tests/integration/test_live_dss_features.py

git commit -m "test: add guarded live plugin coverage"
```

## Completion Checklist
- [ ] Plugin API reference file exists and validates.
- [ ] Unit tests for plugin service and CLI parse pass.
- [ ] Mutating calls remain dry-run by default.
- [ ] Plugin docs in skill references kept offline with URL refresh policy.
- [ ] README includes plugin command examples.
