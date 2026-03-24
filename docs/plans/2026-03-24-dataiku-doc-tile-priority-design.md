# Dataiku Tile Priority Design

Goal: prevent documentation-context overload by implementing DSS capability in tile groups with explicit handoff points.

This roadmap aligns with the component tiers in `docs/plans/2026-03-24-dataiku-doc-tile-architecture.md`.

## Scope

- Base this repo on already-scaffolded wrapper and skill layout.
- Keep implementation strictly to documented Dataiku Python API methods.
- Keep execution safe-first: read-before-write, dry-run, diff previews.

## Tile order (authoritative)

1. Concepts + client access
   - `07-concepts.md`
   - `01-dss-client.md`
2. Data processing core
   - `03-recipes.md`
   - `08-datasets.md`
3. App runtime
   - `04-webapps.md`
4. GenAI control plane
   - `05-agents-and-tools.md`
5. Orchestration + validation
   - `09-scenarios.md`
   - `06-test-strategy.md`

## Stage prompts for each segment

### Stage 1 prompt
Use only the concept/client references to validate safe project-scoped operations:
- Resolve and confirm project target.
- Confirm existing client and config flow.

### Stage 2 prompt
Use recipes and datasets references:
- Treat recipe updates as code changes with run/smoke policy.
- Treat dataset edits as dependency-aware changes.

### Stage 3 prompt
Use webapps reference:
- Work only on existing webapps.
- Use backend smoke before any browser checks.

### Stage 4 prompt
Use agents/tools references:
- Keep raw-settings patch/save as the primary mutation contract.
- Use query/run as smoke checks; lifecycle methods only when explicitly requested.

### Stage 5 prompt
Use scenarios/test references:
- Use scenarios for repeatable validation after repo-level changes.
- Capture `project_key`, `scenario_id`, `run_id`, `outcome`, `failing_steps`.

## Compaction guard

- After each stage:
  - keep only accepted API surface
  - keep current failing/passing tests list
  - keep the next-stage command set
