# Dataiku DSS Skill Reference Index

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/index.html
  - https://developer.dataiku.com/latest/api-reference/python/index.html
  - https://developer.dataiku.com/latest/getting-started/dataiku-python-apis/index.html
  - https://developer.dataiku.com/latest/concepts-and-examples/datasets/index.html
  - https://developer.dataiku.com/latest/concepts-and-examples/datasets/datasets-other.html
  - https://developer.dataiku.com/latest/api-reference/python/datasets.html
  - https://developer.dataiku.com/latest/api-reference/python/scenarios.html
  - https://developer.dataiku.com/latest/concepts-and-examples/scenarios.html
  - https://developer.dataiku.com/latest/tutorials/webapps/
  - https://developer.dataiku.com/latest/tutorials/genai/agents-and-tools/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/api/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/api-llm/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/common/impersonation/index.html
  - https://developer.dataiku.com/latest/tutorials/webapps/gen-ai.html
  - https://developer.dataiku.com/latest/api-reference/python/projects.html
  - https://developer.dataiku.com/latest/api-reference/python/webapps.html
  - https://developer.dataiku.com/latest/api-reference/python/agents.html
  - https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html
  - https://doc.dataiku.com/dss/latest/concepts/index.html
  - https://doc.dataiku.com/dss/latest/concepts/projects/index.html
  - https://doc.dataiku.com/dss/latest/flow/index.html
  - https://doc.dataiku.com/dss/latest/webapps/index.html
  - https://doc.dataiku.com/dss/latest/agents/index.html

## What to use in this repo

- `DSSClient` is the external Python entry point for DSS access.
- `DSSProject` is the main project handle for recipes, libraries, webapps, scenarios, agents, tools, and datasets.
- Use project libraries for reusable Python code.
- Prefer documented project/object handles over raw REST calls.

## Repo mapping

- Local wrapper package: `src/dku_skill/`
- Skill instructions: `.agents/skills/dataiku-dss-dev/SKILL.md`
- Repo config template: `config/dss.toml.example`
- Final runtime config: `config/dss.toml` locally only
