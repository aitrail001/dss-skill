# Dataiku Doc Tile Architecture

## Component Tiers

1. **Connectivity & Context**
   - Resolve DSS target and project context
   - Validate safe read paths and access
   - Confirm credentials and target project explicitly

2. **Data & Flow**
   - Datasets, managed folders, and partitions
   - Recipes and code assets
   - Library-backed utility modules and run dependencies

3. **Runtime Surfaces**
   - Webapps (existing-app edit flow only)
   - Visual smoke checks (backend/API-first)
   - Restart and validation contracts

4. **AI Runtime**
   - Agents and tools
   - Raw-settings patch/read-save cycle
   - Querying and minimal action runs for smoke verification

5. **Orchestration & Governance**
   - Scenarios run-and-wait summaries
   - Project-level tests and change reporting
   - Rollback guidance for mutating operations

## Coverage Strategy

- Keep stage boundaries explicit in references so context stays bounded.
- Keep writes behind `dry_run` and `diff` by default.
- Keep each new stage additive; no stage bypass without explicit migration.

## Mapping to existing references

- Stage 1 references:
  - `07-concepts.md`, `01-dss-client.md`
- Stage 2 references:
  - `08-datasets.md`, `03-recipes.md`
- Stage 3 references:
  - `04-webapps.md`
- Stage 4 references:
  - `05-agents-and-tools.md`
- Stage 5 references:
  - `09-scenarios.md`, `06-test-strategy.md`
