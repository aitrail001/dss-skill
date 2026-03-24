# Dataiku Docs Tile Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Expand the DSS skill implementation in small, context-safe stages using Dataiku docs tile coverage (developer guide + DSS docs), with all production-impacting changes gated behind dry-run, local tests, and explicit runtime checks.

**Architecture:** Keep one control plane in `src/dku_skill` (config, client, services, CLI), and keep knowledge surfaces in `.agents/skills/dataiku-dss-dev/` references and SKILL workflow instructions. Add capability incrementally by doc-tile group to avoid context bloat.

**Tech Stack:** Python 3.13+, dataiku-api-client, argparse CLI, pytest with `unit|integration|e2e` markers.

---

## Stage 1: Tile Curation and Safe Scope Boundaries

**Files:**
- Add: `docs/plans/2026-03-24-dataiku-doc-tile-priority-design.md`
- Modify: `.agents/skills/dataiku-dss-dev/references/00-doc-index.md`
- Modify: `.agents/skills/dataiku-dss-dev/SKILL.md`

**Step 1: Write the failing test**

Create `tests/unit/test_reference_catalog.py` to validate that each reference file required for this repo includes:
- `Target DSS version`
- `Last verified`
- `Official source URLs`
- at least one method/API bullet list item

```python
def test_reference_files_include_version_last_verified_and_urls():
    # parse markdown files under .agents/skills/dataiku-dss-dev/references and assert schema
    ...
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_reference_catalog.py -q`
Expected: FAIL for schema violations on one or more reference files.

**Step 3: Write minimal implementation**

- Add the manifest test file and a small markdown parser in `src/dku_skill/reference_catalog.py`.
- Make `docs/plans/...design` from tile order and map each tile family to command scope.
- Update `00-doc-index.md` with explicit stage order and source-verified date.
- Update SKILL trigger notes so context stage is explicit (e.g., “concepts -> datasets -> recipes -> webapps -> agents/tools -> scenarios”).

**Step 4: Run test to verify pass**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_reference_catalog.py -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add docs/plans/2026-03-24-dataiku-doc-tile-priority-design.md \
  .agents/skills/dataiku-dss-dev/references/00-doc-index.md \
  .agents/skills/dataiku-dss-dev/SKILL.md \
  src/dku_skill/reference_catalog.py \
  tests/unit/test_reference_catalog.py
git commit -m "chore: add staged Dataiku docs tile catalog and validation checks"
```

After this stage, compact context by keeping only:
- Approved tile order
- Stage order
- Test command for catalog validation

## Stage 2: Concepts + Project APIs First

**Files:**
- Modify: `.agents/skills/dataiku-dss-dev/references/07-concepts.md`
- Modify: `.agents/skills/dataiku-dss-dev/references/01-dss-client.md`
- Add: `docs/plans/2026-03-24-dataiku-doc-tile-prompts.md` (stage prompts)

**Step 1: Write the failing test**

Extend `tests/unit/test_reference_catalog.py` with checks for new mandatory headings.

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_reference_catalog.py -q`
Expected: FAIL because prompt file or section keys are missing.

**Step 3: Write minimal implementation**

- Add concise stage prompt file for:
  - `concepts`: project/flow/datasets dependency risk
  - `projects`: project discovery, selection, and safe defaults
- Add stage-specific guardrails in `.agents/.../SKILL.md` for project-scoped operations.

**Step 4: Run test to verify pass**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_reference_catalog.py -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add .agents/skills/dataiku-dss-dev/references/07-concepts.md \
  .agents/skills/dataiku-dss-dev/references/01-dss-client.md \
  .agents/skills/dataiku-dss-dev/SKILL.md \
  docs/plans/2026-03-24-dataiku-doc-tile-prompts.md \
  tests/unit/test_reference_catalog.py
git commit -m "docs: stage concept/project knowledge for DSS tile rollout"
```

After this stage, compact context by keeping only:
- Approved order for “concept-first” execution
- Mandatory project-scoped safety constraints
- Minimal reference validation checks

## Stage 3: Recipes and Data Processing Runtime

**Files:**
- Modify: `.agents/skills/dataiku-dss-dev/references/03-recipes.md`
- Modify: `src/dku_skill/services/recipes.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_services.py`

**Step 1: Write the failing test**

Add/extend unit tests around builder workflow helpers and safe defaults.

```python
def test_recipe_create_python_uses_declared_input_output_and_overwrite_flags():
    # mock project.new_recipe and ensure with_input / with_new_output_dataset / with_script are called
    ...
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k recipe_create_python -q`
Expected: FAIL due to missing invocation assertions.

**Step 3: Write minimal implementation**

- Ensure recipe creation surface explicitly validates `project.new_recipe("python")`.
- Keep payload/write/read/status/run untouched from current behavior unless docs introduce new mandatory flags.
- Add/adjust CLI arguments only for documented fields and dry-run defaults.

**Step 4: Run test to verify pass**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k recipe_create_python -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/recipes.py \
  src/dku_skill/cli.py \
  tests/unit/test_services.py \
  .agents/skills/dataiku-dss-dev/references/03-recipes.md
git commit -m "feat: tighten python recipe builder flow validation"
```

After this stage, compact context by keeping only:
- Recipe API calls confirmed by tests
- Safe defaults and flags for write actions
- CLI command set supported for docs tile group

## Stage 4: Webapp API Expansion (API-First)

**Files:**
- Modify: `.agents/skills/dataiku-dss-dev/references/04-webapps.md`
- Modify: `src/dku_skill/services/webapps.py`
- Modify: `tests/unit/test_services.py`
- Modify: `tests/integration/test_live_dss_features.py` (optional scaffold only)

**Step 1: Write the failing test**

Add a unit test for route-safe backend call behavior:

```python
def test_webapp_request_supports_query_method_with_payload_defaults():
    # verify call_backend supports POST + payload and surfaces method/path
    ...
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k webapp_request -q`
Expected: FAIL for missing/insufficient method/path handling.

**Step 3: Write minimal implementation**

- Ensure `webapp request` command explicitly documents route path and method contract.
- Add fallback-safe helpers for webapp backend URL route validation.
- Keep webapp restart smoke behavior as dry-run-first.

**Step 4: Run test to verify pass**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k webapp_request -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/webapps.py \
  src/dku_skill/cli.py \
  tests/unit/test_services.py \
  .agents/skills/dataiku-dss-dev/references/04-webapps.md
git commit -m "feat: tighten webapp route request behavior and docs"
```

If API smoke is safe in your instance, add integration validation:

Run: `DKU_LIVE_DSS=1 DKU_DSS_ALLOW_MUTATIONS=0 DKU_DSS_TEST_WEBAPP=<id> PYTHONPATH=src python -m pytest tests/integration/test_live_dss_features.py -k webapp_get_patch_restart_smoke -q`

After this stage, compact context by keeping only:
- Webapp API contract: list/get/patch/restart/smoke/request
- Backend route validation behavior and fallback expectations

## Stage 5: Agents and Tools + LLM-Mesh Guidance

**Files:**
- Modify: `.agents/skills/dataiku-dss-dev/references/05-agents-and-tools.md`
- Modify: `src/dku_skill/services/agents.py`
- Modify: `src/dku_skill/services/tools.py`
- Modify: `tests/unit/test_services.py`

**Step 1: Write the failing test**

Add tests that assert raw-setting read-patch-save flow remains unchanged for:
- `agent.query` and tool query-safe message payloads
- `tool.describe_tool_call` and `as_langchain_structured_tool` capability checks are optional

```python
def test_agent_query_uses_as_llm_and_dry_run():
    # query path is explicit and safe when not applying
    ...
```

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k "agent_query or tool_describe_tool_call" -q`
Expected: FAIL.

**Step 3: Write minimal implementation**

- Keep existing flow and only add wrapper guards if docs now require stricter handling.
- Ensure no lifecycle calls (`wake-up`, `shutdown`, `delete`) without explicit flags.
- Update references for required plugin-agent and tool-mesh safety notes.

**Step 4: Run test to verify pass**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k "agent_query or tool_describe_tool_call" -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/agents.py \
  src/dku_skill/services/tools.py \
  tests/unit/test_services.py \
  .agents/skills/dataiku-dss-dev/references/05-agents-and-tools.md
git commit -m "feat: reinforce agent/tool API-safe query/run reference behavior"
```

Optional live smoke command:

Run: `DKU_LIVE_DSS=1 DKU_DSS_ALLOW_NON_SAFE_PROJECT=0 DKU_DSS_ALLOW_RUNS=1 DKU_DSS_TEST_AGENT=<agent_id> DKU_DSS_ALLOW_AGENT_QUERY=1 PYTHONPATH=src python -m pytest tests/integration/test_live_dss_features.py -k agent_get_create_patch_query -q`

After this stage, compact context by keeping only:
- Agent/tool raw-settings patch/save flow
- LLM-mesh query safety constraints
- Explicit flags for non-default lifecycle actions

## Stage 6: Scenario and Test Strategy Hardening

**Files:**
- Modify: `.agents/skills/dataiku-dss-dev/references/09-scenarios.md`
- Modify: `src/dku_skill/services/scenarios.py`
- Modify: `src/dku_skill/cli.py`
- Modify: `tests/unit/test_services.py`
- Modify: `tests/integration/test_live_dss_features.py`

**Step 1: Write the failing test**

Add a unit test enforcing `run_and_wait` summary shape (`run_id`, `outcome`, `failing_steps`) from mock run object.

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k scenario_run_and_wait -q`
Expected: FAIL until summary structure is implemented.

**Step 3: Write minimal implementation**

- Ensure service summary remains stable and explicit.
- Keep scenario selection explicit via `--scenario` or defaults.
- Add docs notes for run-readiness gating in tests.

**Step 4: Run test to verify pass**

Run: `PYTHONPATH=src python -m pytest tests/unit/test_services.py -k scenario_run_and_wait -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add src/dku_skill/services/scenarios.py \
  src/dku_skill/cli.py \
  tests/unit/test_services.py \
  tests/integration/test_live_dss_features.py \
  .agents/skills/dataiku-dss-dev/references/09-scenarios.md
git commit -m "feat: harden scenario summaries and test strategy notes"
```

After this stage, compact context by keeping only:
- Scenario run contracts and acceptance summary fields
- Approval gates for live scenario execution

## Stage 7: Final Integration Sweep

**Files:**
- Modify: `tests/unit/test_config.py`
- Modify: `tests/unit/test_diffing.py`
- Modify: `tests/unit/test_patching.py`
- Modify: `README.md`
- Modify: `docs/` and `.agents/.../references/*.md` if newly discovered APIs need ordering updates

**Step 1: Write the failing test**

Add/extend smoke checks for dry-run enforcement on all mutating commands touched above.

**Step 2: Run it to verify it fails**

Run: `PYTHONPATH=src python -m pytest tests/unit -k "dry_run or patch or diff" -q`
Expected: FAIL on newly defined safety checks.

**Step 3: Write minimal implementation**

- Ensure all mutating services return structured diff/changed/audit fields and keep rollback guidance in messages.
- Update README command cheatsheet in staged order.

**Step 4: Run test to verify pass**

Run: `PYTHONPATH=src python -m pytest tests/unit -q`
Expected: PASS.

**Step 5: Commit**

```bash
git add tests/unit/test_config.py tests/unit/test_diffing.py tests/unit/test_patching.py README.md \
  .agents/skills/dataiku-dss-dev/references
git commit -m "test: harden dry-run and mutation guardrails for staged DSS rollout"
```

Final local verification (no DSS):

```bash
PYTHONPATH=src python -m pytest tests/unit -q
PYTHONPATH=src python -m pytest tests/unit --maxfail=1 -q
```

Final live verification on safe test project:

```bash
DKU_LIVE_DSS=1 DKU_DSS_ALLOW_MUTATIONS=1 DKU_DSS_ALLOW_RUNS=1 \
PYTHONPATH=src python -m pytest -m "integration and e2e" tests/integration/test_live_dss_features.py -q
```

---

Plan complete and saved to `docs/plans/2026-03-24-dataiku-doc-tile-implementation-plan.md`.

Two execution options:

1. Subagent-Driven (this session) — use `superpowers:subagent-driven-development` and review each task before moving to the next.
2. Parallel Session (separate) — hand the file to a fresh session with `superpowers:executing-plans` and run tasks in milestones.
