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

- A project is the primary work container in DSS and exposes one Flow for the project’s datasets and recipes.
- The flow is a lineage graph; recipe and dataset changes can trigger dependency-aware recomputation of downstream nodes.
- A dataset is the core structured object (analogous to a SQL table with a stable schema); recipes read inputs and write outputs.
- A scenario is a scheduled or manual orchestration unit for a set of steps (including custom Python and step-based actions).
- Managed datasets are created and owned by DSS, while external datasets are sourced from outside storage.
- For incremental use cases, partitioning defines independent computation units (partitions can be recomputed independently when applicable).

## What this means for safe skill usage

- Require `--project` on every mutating command.
- Read current state before patches (`list/get/read`) to prevent unintended dependency-side effects.
- Keep mutations project-local unless explicitly requested to touch other projects.
- After recipe or dataset logic edits, validate through scenario or run-style checks because Flow-level dependencies may require downstream refreshes.
- For partitioned flows, prefer narrow partitioned runs when possible instead of broad recompute operations.
- Avoid unsafe assumptions about schema or ownership; managed dataset behavior can imply broader blast radius.
- For scenario checks, pass `--scenario` explicitly or set `defaults.scenario_id`; avoid first-available targeting.

## Commands to anchor workflow

- `dku-skill projects list` before targeting an unfamiliar environment.
- `dku-skill scenario run-and-wait --project <project>` after recipe changes when available.
- `dku-skill webapp list --project <project>` before patch/restart on a specific webapp.
- `dku-skill agent query --project <project>` for quick API-first smoke checks.
