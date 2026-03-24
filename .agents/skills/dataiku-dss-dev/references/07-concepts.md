# DSS Basic Concepts for Skill Operations

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://doc.dataiku.com/dss/latest/concepts/index.html
  - https://doc.dataiku.com/dss/latest/concepts/projects/index.html
  - https://doc.dataiku.com/dss/latest/flow/index.html
  - https://doc.dataiku.com/dss/latest/webapps/index.html
  - https://doc.dataiku.com/dss/latest/agents/index.html

## Core mental model

- A **project** is the unit of work in DSS and has a single Flow graph (`Flow`).
- The Flow is the dataset/recipe graph; changing inputs or recipe definitions can trigger downstream recomputation.
- A **dataset** is the core structured data object and is the main contract boundary for recipe tests.
- A **recipe** is a transformation from input datasets to output datasets.
- A **scenario** is a deterministic or scheduled orchestration action for Flow-aligned steps (including custom Python scenarios). Use scenarios as repeatable execution envelopes for validation.
- **Managed** datasets are owned by DSS (schema/table lifecycle is controlled by DSS); **external** datasets come from outside connections.

## Mandatory project-first guardrails

- Project scope is the default blast-radius boundary. Require `--project` for all mutating operations.
- Read project state before any write:
  - list objects, inspect dependent objects
  - confirm expected owners/schemas
- Use `defaults.project_key` only for non-mutating defaults or when an explicit `--project` is absent.
- For non-production safety, prefer project keys containing `DEV`, `TEST`, `SANDBOX`, `WORKSHOP`, or `DEMO`.

## Scenario-specific implications

- Treat scenario changes as potentially broad impact even when touching one recipe/library asset; scenarios drive run order and visibility across dependencies.
- For acceptance, prefer:
  - `dku-skill scenario run-and-wait --project <KEY> --scenario <ID>`
  - direct recipe run only when the scenario context is intentionally narrow.
- Keep scenario selection explicit:
  - configure `defaults.scenario_id`, or pass `--scenario` explicitly for each run.

## Implications for this skill

- Always require `--project` for every mutating command.
- Treat write operations as project-scoped and do not apply the same mutation to unspecified projects.
- Use read-before-write for datasets/recipes/webapps/agents/tools to capture existing state and avoid hidden dependency impact.
- Prefer running checks through existing tests and scenarios when recipe logic changes because Flow rebuilds are dependency-aware.
- Be conservative on managed objects (especially managed datasets used by multiple recipes).
- For partitioned data concepts, avoid broad/full runs in production; use dedicated dev/test projects or partitions where feasible.

## Webapps and AI surface concepts

- Webapps can be standard, Bokeh, Shiny, Dash, or Streamlit types; keep the skill's edits to already-existing webapps and validate through backend/API routes first.
- AI Agents are described as a full enterprise environment for build/run/evaluate/monitor/expose workflows; this skill focuses on safe development primitives (read/update/query/inspect) first.

## Useful commands for concept-aware workflow

- `dku-skill webapp list --project ...` before any patch/restart.
- `dku-skill scenario run-and-wait --project ... --scenario ...` after recipe or library changes.
- `dku-skill agent query --project ...` for quick API-first smoke checks.

## Local summary

- Core operational concept in this skill is project-first isolation: every major action is bounded to a project target.
- Concepts drive blast-radius decisions (flow, scenario dependency, managed/shared assets).
- The command sequence is always: inspect → patch plan → dry-run → optional apply → API-first verification.

## Offline execution mode

- Use this document as a context map when deciding if a requested action is safe for automation.
- It is enough for local workflow planning, safe defaults, and choosing read-before-write gates.
- Internet calls are only needed for external API contract verification, not to execute local planning.

## Internet refresh policy

- When to fetch:
  - Dataiku concept definitions that affect architecture safety (Flow/orchestration/project boundaries) are updated.
- Why fetch:
  - Safety assumptions in the skill are directly tied to concepts like scenario orchestration and dependency impact.
- How:
  - Refresh from core docs and then align workflow examples/guardrails in this file and `SKILL.md`.
