# Dataiku DSS Skill Reference Index

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/index.html
  - https://developer.dataiku.com/latest/api-reference/python/index.html
  - https://developer.dataiku.com/latest/getting-started/dataiku-python-apis/index.html
  - https://developer.dataiku.com/latest/concepts-and-examples/datasets/index.html
  - https://developer.dataiku.com/latest/concepts-and-examples/datasets/datasets-other.html
  - https://developer.dataiku.com/latest/api-reference/python/projects.html
  - https://developer.dataiku.com/latest/api-reference/python/datasets.html
  - https://developer.dataiku.com/latest/api-reference/python/scenarios.html
  - https://developer.dataiku.com/latest/concepts-and-examples/scenarios.html
  - https://doc.dataiku.com/dss/latest/concepts/index.html
  - https://doc.dataiku.com/dss/latest/concepts/projects/index.html
  - https://doc.dataiku.com/dss/latest/flow/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/
  - https://developer.dataiku.com/latest/tutorials/genai/agents-and-tools/index.html
  - https://doc.dataiku.com/dss/latest/webapps/index.html
  - https://doc.dataiku.com/dss/latest/agents/index.html
  - https://developer.dataiku.com/latest/api-reference/python/agents.html
  - https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html
  - https://developer.dataiku.com/latest/api-reference/python/webapps.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/api/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/api-llm/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/impersonation/index.html

## What to use in this repo

- `DSSClient` is the external Python entry point for DSS access.
- `DSSProject` is the main project handle for recipes, libraries, webapps, scenarios, agents, tools, and datasets.
- Use project libraries for reusable Python code.
- Prefer documented project/object handles over raw REST calls.

## Local summary

- This repository implements a typed DSS wrapper and CLI around documented `dataikuapi.DSSClient` flows.
- The main operational loop is local: read DSS state, compute diffs, apply optional dry-run, then run API-first checks.
- The skill focuses first on deterministic operations (libraries, recipes, scenarios, webapps, agents, tools) before adding broader DSS surface area.

## Offline execution mode

- You can use this reference file as the source of truth for command usage, guardrails, and service behavior in normal runs.
- Offline mode covers command selection, diff strategy, and run/test ordering for the assets already supported by this repo.
- Internet access is only required to verify upstream API behavior against a new DSS version or when unknown method behavior is observed in runtime tests.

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
  - 5. Orchestration and tests (`09-scenarios.md`, `06-test-strategy.md`)

## Repo mapping

- Local wrapper package: `src/dku_skill/`
- Skill instructions: `.agents/skills/dataiku-dss-dev/SKILL.md`
- Repo config template: `config/dss.toml.example`
- Final runtime config: `config/dss.toml` locally only
