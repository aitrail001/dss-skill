# Dataiku Docs Tile Prompts

Use one prompt per tile stage to keep DSS context bounded.

## Prompt: Stage 1 — Concepts

`You are implementing Stage 1 for the DSS skill. Read only 07-concepts.md and 01-dss-client.md. Identify project scoping constraints, safe default behavior, and API entry points. Do not add APIs. Return only a 3-item safety summary and proposed first commands (ping, projects list, project-scoped read).`

## Prompt: Stage 2 — Recipes and Datasets

`You are implementing Stage 2 for the DSS skill. Read only 03-recipes.md and 08-datasets.md. Use only documented methods for create/list/read/write/run/status/build. Return only recipe and dataset command deltas plus dry-run and rollback implications. Keep webapps/agents unchanged.`

## Prompt: Stage 3 — Webapps

`You are implementing Stage 3 for the DSS skill. Read only 04-webapps.md. Use only existing webapps flow methods (list/get/patch/restart/smoke/request). Include API-first smoke route checks first; no browser workflow unless explicitly required.`

## Prompt: Stage 4 — Agents and Tools

`You are implementing Stage 4 for the DSS skill. Read only 05-agents-and-tools.md and llm-mesh references. Maintain raw-settings patch/save workflow for agents/tools; avoid lifecycle side effects by default. Return only command additions and safety checks required before query/run/tool calls.`

## Prompt: Stage 5 — Scenarios

`You are implementing Stage 5 for the DSS skill. Read only 09-scenarios.md and 06-test-strategy.md. Keep scenario selection explicit, use run-and-wait summaries for acceptance, and list required markers for integration/e2e execution.`

