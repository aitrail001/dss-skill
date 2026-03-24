# Dataiku DSS Skill Reference Index

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/projects.html
  - https://developer.dataiku.com/latest/api-reference/python/datasets.html
  - https://developer.dataiku.com/latest/api-reference/python/recipes.html
  - https://developer.dataiku.com/latest/api-reference/python/scenarios.html
  - https://developer.dataiku.com/latest/api-reference/python/webapps.html
  - https://developer.dataiku.com/latest/api-reference/python/agents.html
  - https://developer.dataiku.com/latest/api-reference/python/plugins.html#gsc.tab=0
  - https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html
  - https://developer.dataiku.com/latest/getting-started/dataiku-python-apis/index.html
- Conceptual context used by this repo:
  - https://doc.dataiku.com/dss/latest/concepts/index.html
  - https://doc.dataiku.com/dss/latest/flow/index.html

## What to use in this repo

- `DSSClient` is the external Python entry point for DSS access.
- `DSSProject` is the main project handle for recipes, libraries, webapps, scenarios, agents, tools, plugins, and datasets.
- Use project libraries for reusable Python code.
- Prefer documented project/object handles over raw REST calls.
- Current CLI command coverage:
  - projects, connections, flow, managed folder, jobs, library, dataset, recipe, scenario, webapp, deployment, dashboard, permissions, agent, tool, plugin.
- Dry-run and diff-first is enforced in all mutating commands that use mutation-capable service methods.

## Local summary

- This repository implements a typed DSS wrapper and CLI around documented `dataikuapi.DSSClient` flows.
- Local operating loop: read-only inspection, diff preview, explicit apply, then API-first verification.
- The default local workflow for webapps, agents, tools, and scenarios remains conservative: no implicit writes and no silent behavior assumptions.

## Offline execution mode

- You can use this reference file as the source of truth for command usage and guardrails in normal runs.
- Offline mode is suitable for command planning, payload drafting, and review of rollback guidance for supported commands.
- Internet is required only when a new DSS version/SDK changes method signatures or runtime checks fail with contract mismatch.

## Internet refresh policy

- When to fetch:
  - DSS major/minor upgrade or client SDK bump.
  - Runtime errors indicate API/contract drift (new required params, missing methods, changed payload shape).
  - You need features beyond current `v14` coverage or official examples required for new workflows.
- Why fetch:
  - Keep CLI and wrapper behavior aligned with the current official API contract.
  - Avoid stale assumptions that can cause unsafe write-time behavior in live DSS.
- How:
- Update the URLs in this file and the affected component reference file.
- Re-run local unit tests and non-destructive live smoke tests.
- Bump `Last verified` in every touched reference and adjust service code only after tests confirm behavior.

## Stage-Order for Tile Rollout

- Component Stage Map:
  - 1. Concepts and project boundaries (`07-concepts.md`, `01-dss-client.md`)
  - 2. Core runtime assets (`08-datasets.md`, `03-recipes.md`)
  - 3. Webapps (`04-webapps.md`)
  - 4. AI runtime (`05-agents-and-tools.md`)
  - 5. LLM Mesh (`10-llm-mesh.md`)
  - 6. Plugins (`11-plugins.md`)
  - 7. Orchestration and tests (`09-scenarios.md`, `06-test-strategy.md`)

## Repo mapping

- Local wrapper package: `src/dku_skill/`
- Skill instructions: `.agents/skills/dataiku-dss-dev/SKILL.md`
- Repo config template: `config/dss.toml.example`
- Final runtime config: `config/dss.toml` locally only
