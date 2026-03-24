# Dataiku Full Component Coverage Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Expand the DSS skill from core data/code assets to a staged, doc-first implementation that covers all major Dataiku components in safe read-before-write workflows.

**Architecture:** Keep `dku_skill` as a thin orchestration layer: one client entry (`client.py`), config-driven targeting, typed service modules per component family, and CLI commands generated from scoped reference files. Every mutating flow uses dry-run first, diff preview, explicit object targeting, and rollback guidance.

**Tech Stack:** Python 3.13, `dataikuapi` DSS Python client, argparse CLI, pytest (`unit`, `integration`, `e2e`), optional Playwright for browser-only checks.

---

## Design Summary (from tile skim)

From the DSS docs nav surfaces, this skill should be staged in bounded layers to avoid context bloat:

1. **Context & connectivity layer**
   - DSS client, projects, users/groups visibility, permissions/readiness
   - Safe connection/config behavior and home-fallback/secret hygiene
2. **Data foundation layer**
   - Datasets, managed folders, connections, partitions, data collections
3. **Flow computation layer**
   - Flow objects, recipes (visual + code), runs/jobs, code environments, scenarios
4. **AI runtime layer**
   - Agents, tools, LLM mesh, webapps, prompt/code execution surfaces
5. **Deployment/operations layer**
   - Applications/API deployer/API Node, deployments, checks/metrics, dashboards
6. **Governance/advanced layer**
   - Plugins, users/projects governance signals, administration-adjacent read APIs

### Stage prompts (context-safe)

- **Stage 1 Prompt:**  
  “Use only docs and APIs for Dataiku API client + project/session basics. Record project-safe selectors and explicit read-before-write rules before touching any mutating API.”
- **Stage 2 Prompt:**  
  “Use only dataset/folder/connection concepts from docs. Add read/list/create/patch operations with immutable diff previews and explicit dry-run defaults.”
- **Stage 3 Prompt:**  
  “Use only recipe/flow/job/scenario docs. Keep orchestration smoke checks (`run`/`run_and_wait`) after code changes.”
- **Stage 4 Prompt:**  
  “Use only AI + webapps docs. Restrict webapps to existing-app edit + restart/smoke; add agents/tools with raw-settings patch + query/run validation.”
- **Stage 5 Prompt:**  
  “Use only deployment/app/admin docs. Start as read-only inventory and health-check commands; gate writes behind explicit feature flags.”

## Implementation Plan

Execution references: `@brainstorming`, `@test-driven-development`, `@tdd-workflow`, `@e2e-testing` and the existing skill skill files under `.agents/skills/dataiku-dss-dev/`.

### Task 1: Expand documentation staging and topic map

**Files:**
- Create: `docs/plans/2026-03-24-dataiku-doc-tile-architecture.md`
- Modify: `docs/plans/2026-03-24-dataiku-doc-tile-priority-design.md`
- Modify: `.agents/skills/dataiku-dss-dev/references/00-doc-index.md`
- Modify: `tests/unit/test_reference_catalog.py`

**Step 1: Write the failing test**

```python
def test_reference_map_includes_component_tiers_and_order():
    issues = validate_reference_root(Path(".agents/skills/dataiku-dss-dev/references"))
    assert "Missing required field: Component Stage Map" not in str(issues)
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src pytest tests/unit/test_reference_catalog.py -k "reference_map_includes_component_tiers_and_order" -v`
Expected: FAIL due to missing validator output.

**Step 3: Write minimal implementation**

Create the architecture/strategy doc, extend `00-doc-index.md` with ordered topic tiers, and update `test_reference_catalog` schema expectations to enforce tier metadata (for reference file readiness gating).

**Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/unit/test_reference_catalog.py::ReferenceCatalogTests::test_reference_file_has_required_fields -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add docs/plans/2026-03-24-dataiku-doc-tile-architecture.md \
  docs/plans/2026-03-24-dataiku-doc-tile-priority-design.md \
  .agents/skills/dataiku-dss-dev/references/00-doc-index.md \
  tests/unit/test_reference_catalog.py
git commit -m "docs: add staged topic tiers for full DSS coverage"
```

After this stage, compact context to:
- fixed topic order to use per stage
- required reference schema fields
- single source of truth for component priority

### Task 2: Add first new component coverage modules (project/project-structure)

**Files:**
- Create: `src/dku_skill/services/projects.py`
- Modify: `src/dku_skill/services/__init__.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_services.py`
- Modify: `tests/unit/test_cli.py`

**Step 1: Write the failing test**

```python
def test_project_list_get_requires_explicit_project_when_mutating():
    service = ProjectsService(mock_project)
    with pytest.raises(ValidationError):
        service.set_settings(project_id="", settings={}, dry_run=False)
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py -k project_list_get_requires_explicit_project_when_mutating -v`
Expected: FAIL because `ProjectsService` is not yet implemented.

**Step 3: Write minimal implementation**

Implement a read-first `ProjectsService` (`list`, `get`, `settings`, `rename`, `get_membership_summary`) with explicit project checks and dry-run for mutating operations. Wire `dku-skill projects ...` commands.

**Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py -k "project_" -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/projects.py src/dku_skill/services/__init__.py \
  src/dku_skill/cli.py tests/unit/test_services.py tests/unit/test_cli.py
git commit -m "feat: add project-level service and CLI commands"
```

After this stage, compact context to:
- project-level service contract
- required explicit selection behavior
- CLI mapping from doc concepts

### Task 3: Expand Flow/Data Plane coverage (datasets + managed folders + partitions + connections)

**Files:**
- Create: `src/dku_skill/services/flow.py`
- Create: `src/dku_skill/services/managed_folders.py`
- Create: `src/dku_skill/services/connections.py`
- Modify: `src/dku_skill/services/__init__.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_services.py`
- Modify: `tests/integration/test_live_dss_features.py`

**Step 1: Write the failing test**

```python
def test_dataset_and_managed_folder_read_before_write_guarded():
    svc = DatasetsService(project)
    before = svc.get_definition("sales_raw")
    plan = FolderService(project).patch("data/..", {"tag": "dku-skill-test"}, dry_run=True)
    assert plan["dry_run"] is True
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py -k flow_and_data_plane -v`
Expected: FAIL because services and CLI routes do not yet exist.

**Step 3: Write minimal implementation**

Implement read/list/get/set for managed folders, dataset partitions listing, and connection summaries (non-mutating) from docs; keep writes behind dry-run with structured diffs. Add integration tests guarded by `DKU_DSS_ALLOW_MUTATIONS`.

**Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py tests/integration/test_live_dss_features.py -k "data_plane" -v`
Expected: PASS on local mocks and skipped/marked live test behavior.

**Step 5: Commit**

```bash
git add src/dku_skill/services/flow.py src/dku_skill/services/managed_folders.py \
  src/dku_skill/services/connections.py src/dku_skill/services/__init__.py \
  src/dku_skill/cli.py tests/unit/test_services.py tests/integration/test_live_dss_features.py
git commit -m "feat: add flow-level and data-plane services"
```

After this stage, compact context to:
- covered mutable data-plane objects
- safe patterns for folder/dataset mutation
- integration guard flags needed for write actions

### Task 4: Expand computation coverage (recipes/jobs/scenarios/flow ops)

**Files:**
- Create: `src/dku_skill/services/jobs.py`
- Modify: `src/dku_skill/services/recipes.py`
- Modify: `src/dku_skill/services/scenarios.py`
- Modify: `src/dku_skill/services/__init__.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_services.py`
- Modify: `tests/integration/test_live_dss_features.py`

**Step 1: Write the failing test**

```python
def test_recipe_payload_update_then_run_and_then_scenario_smoke():
    res = RecipesService(project).write("build_sales", "print('ok')", dry_run=True)
    assert res["dry_run"] is True
    with pytest.raises(ValidationError):
        JobsService(project).run("", dry_run=False)
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py -k "recipe_payload_update_or_job" -v`
Expected: FAIL on missing JobsService and stricter guard cases.

**Step 3: Write minimal implementation**

Introduce `jobs.py` for safe job-level introspection/status, add recipe helper methods for schema/run artifacts already in roadmap, and scenario run summaries already defined. Add tests for required run/error contract.

**Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py tests/integration/test_live_dss_features.py -k "recipe and scenario" -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/jobs.py src/dku_skill/services/recipes.py \
  src/dku_skill/services/scenarios.py src/dku_skill/services/__init__.py \
  src/dku_skill/cli.py tests/unit/test_services.py tests/integration/test_live_dss_features.py
git commit -m "feat: expand compute orchestration and execution coverage"
```

After this stage, compact context to:
- stable execution summary contract
- recipe + scenario verification flow
- job read/inspect command set

### Task 5: Expand AI/LLM runtime coverage (webapps, agents, tools, llm-mesh)

**Files:**
- Modify: `src/dku_skill/services/agents.py`
- Modify: `src/dku_skill/services/tools.py`
- Modify: `src/dku_skill/services/webapps.py`
- Modify: `src/dku_skill/services/__init__.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_services.py`
- Modify: `tests/integration/test_live_dss_features.py`
- Add: `.agents/skills/dataiku-dss-dev/references/06-ai-runtime.md`

**Step 1: Write the failing test**

```python
def test_webapp_request_method_guard_and_smoke_first_contract():
    result = WebappsService(project).call_backend("wa", path="/health", method="OPTIONS", dry_run=True)
    assert result["method"] == "OPTIONS"
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py -k "webapp_request_method_guard_and_smoke_first_contract" -v`
Expected: FAIL until behavior is implemented.

**Step 3: Write minimal implementation**

Add/normalize AI/runtime API-safe methods: webapp backend requests with allowed-method guard, `agent.as_llm` query result capture, tool raw settings patch flow, and read-only smoke-first checks. Keep webapp creation only when API advertises it.

**Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py tests/integration/test_live_dss_features.py -k "webapp or agent or tool" -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/agents.py src/dku_skill/services/tools.py \
  src/dku_skill/services/webapps.py src/dku_skill/services/__init__.py \
  src/dku_skill/cli.py tests/unit/test_services.py tests/integration/test_live_dss_features.py \
  .agents/skills/dataiku-dss-dev/references/06-ai-runtime.md
git commit -m "feat: harden AI runtime services and smoke-first webapp checks"
```

After this stage, compact context to:
- API-first AI runtime sequence
- webapp request method support matrix
- query/run guardrails

### Task 6: Add deployment/ops and admin inventory modules (read-first, gated writes)

**Files:**
- Create: `src/dku_skill/services/deployments.py`
- Create: `src/dku_skill/services/dashboards.py`
- Create: `src/dku_skill/services/permissions.py`
- Modify: `src/dku_skill/services/__init__.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_services.py`

**Step 1: Write the failing test**

```python
def test_deployment_inventory_is_read_only_by_default():
    result = DeploymentsService(project).list_applications(dry_run=True)
    assert result["project_key"] == project.project_key
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py -k "deployment_inventory_is_read_only_by_default" -v`
Expected: FAIL because these services do not exist yet.

**Step 3: Write minimal implementation**

Add read/list/inspect-only wrappers for deployments/dashboards/permissions with strict dry-run for mutation and explicit allow flags for writes. Add clear refusal messages for non-documented or high-risk operations.

**Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/unit/test_services.py -k "deployment or dashboard or permissions" -v`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/deployments.py src/dku_skill/services/dashboards.py \
  src/dku_skill/services/permissions.py src/dku_skill/services/__init__.py \
  src/dku_skill/cli.py tests/unit/test_services.py
git commit -m "feat: add read-first deployment and operations inventory services"
```

After this stage, compact context to:
- operational inventory endpoints added
- mutation gating policy for admin-like surfaces
- remaining deferred docs/topics

### Task 7: Verification lock-in and rollout prompts

**Files:**
- Modify: `tests/unit/test_reference_catalog.py`
- Modify: `tests/unit/test_config.py`
- Modify: `tests/unit/test_diffing.py`
- Modify: `README.md`
- Modify: `.agents/skills/dataiku-dss-dev/references/06-test-strategy.md` (if stage-specific section is needed)

**Step 1: Write the failing test**

```python
def test_local_test_commands_cover_all_new_stages():
    assert "integration" in pytestmark or "e2e" in str(pytest.main)
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src pytest tests/unit/test_reference_catalog.py -q`
Expected: FAIL because new stage coverage assertions are not yet added.

**Step 3: Write minimal implementation**

Add/extend test utilities for stage coverage checks, keep all new services under unit tests, and ensure live integration markers are explicit plus environment-guarded.

**Step 4: Run test to verify it passes**

Run: `PYTHONPATH=src pytest tests/unit -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_reference_catalog.py tests/unit/test_config.py tests/unit/test_diffing.py \
  README.md docs/plans/2026-03-24-dataiku-full-component-coverage-plan.md \
  .agents/skills/dataiku-dss-dev/references/*.md
git commit -m "test: lock staged coverage and context-safe execution plan"
```

### Stage-by-stage live validation command set

After each stage, run:

- `PYTHONPATH=src pytest tests/unit -q`
- `DKU_LIVE_DSS=1 DKU_DSS_ALLOW_MUTATIONS=0 DKU_DSS_ALLOW_RUNS=0 DKU_DSS_ALLOW_NON_SAFE_PROJECT=0 pytest -m integration tests/integration/test_live_dss_features.py -q`
- `DKU_LIVE_DSS=1 DKU_DSS_ALLOW_MUTATIONS=1 DKU_DSS_ALLOW_RUNS=1 DKU_DSS_ALLOW_AGENT_QUERY=1 DKU_DSS_ALLOW_TOOL_RUN=1 DKU_DSS_ALLOW_NON_SAFE_PROJECT=0 pytest -m e2e tests/integration/test_live_dss_features.py -q`

### Completion handoff

Plan complete and saved to `docs/plans/2026-03-24-dataiku-full-component-coverage-plan.md`.

Two execution options:

1. **Subagent-Driven (this session)** — Use `@superpowers:subagent-driven-development` and `@superpowers:executing-plans`.
2. **Parallel Session (separate)** — Open a fresh session with `@superpowers:executing-plans` and execute with checkpoints.

Which approach do you want?
