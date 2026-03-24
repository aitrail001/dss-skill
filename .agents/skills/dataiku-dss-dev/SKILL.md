---
name: dataiku-dss-dev
description: Develop and test Dataiku DSS project assets through the local `dku-skill` wrapper around `dataikuapi.DSSClient`.
---

# Dataiku DSS Dev Skill

Use this skill when the task touches Dataiku DSS assets such as project libraries, Python recipes, code webapps, agents, agent tools, plugins, or DSS-backed test flows.

## Trigger Conditions

- The user asks to inspect, create, edit, test, or validate Dataiku DSS assets.
- The task mentions DSS projects, recipes, webapps, agents, tools, plugins, scenarios, or project libraries.
- The task needs remote DSS state as the source of truth.

## Operating Rules

- Resolve the DSS target from `config/dss.toml` first. Use env overrides only when needed.
- Prefer project-level API keys and never store secrets in committed files.
- Keep reusable Python logic in project libraries when possible.
- For mutating actions, inspect the current DSS object first, compute a diff, and default to dry-run.
- For webapps, v1 edits existing webapps only.
- For agents and tools, read raw settings, patch them, then save.
- For plugins, read/list first, then patch raw settings and files through preview.
- Prefer local reference summaries in `.agents/skills/dataiku-dss-dev/references/` as the primary source; use internet only on planned refresh.
- Offline reference workflow and refresh triggers are defined in `docs/reference-refresh.md`.
- For agent lifecycle operations (`wake-up`, `shutdown`, `delete`), run status/read-only checks first and default to dry-run.
- For scenario runs, avoid implicit targets: require `--scenario` or `defaults.scenario_id`.
- For dataset changes, treat dependency impact (upstream/downstream) as a first-class risk.
- Prefer API-first verification. Browser E2E is optional scaffolding, not the default first check.
- Every mutating command should return `changed`, `operation_mode`, and a `rollback` suggestion in JSON output.

## Mandatory Workflow

1. Resolve DSS target from config.
2. Inspect the current DSS state for the specific project object before proposing writes.
3. Prefer project-library changes for reusable logic.
4. Run local tests before remote writes when possible.
5. After writes, run the relevant DSS/API checks:
   - recipes: recipe run and/or scenario run
   - datasets: validate changed dataset outputs through recipe/scenario checks before broader publish
   - webapps: backend restart plus smoke path; prefer headless API checks first:
     - `dku-skill webapp request --webapp <id> --method POST --path /query --payload '{"message":"..."}'`
     - `dku-skill webapp smoke --webapp <id> --path /query`
   - scenarios: `dku-skill scenario run-and-wait --project ... --scenario ...` and inspect `project_key`, `scenario_id`, `run_id`, `outcome`
   - agents: API smoke query
  - tools: direct tool run
  - llm mesh: run a safe `agent query` smoke before any setting mutation
  - agents lifecycle: status only in default mode; require explicit lifecycle flags for wake/shutdown/delete
  - plugins: settings + file operations via `plugin` commands; prefer read/list + diff before apply
6. Report:
   - changed DSS assets
   - local tests run
   - remote DSS/API checks run
   - failures or unresolved risks
   - rollback guidance
7. Reconfirm object scope before every write:
   - project-scoped operations must be explicit and intentional.
   - treat `--project` as mandatory for project-bound mutating commands.
   - if a command could impact dependency chains, include a quick state read and diff first.
8. Refresh policy:
   - use local references for routine work;
   - fetch from Dataiku docs only when version/contract drift appears or tests indicate API behavior changes;
   - when refreshed, update affected reference files and bump `Last verified`.

### GenAI and LLM Mesh Notes

- Use `agent query` for primary smoke coverage because it executes the real model pipeline in a low-risk path.
- Prefer raw-settings patch flow (`get` -> diff -> `patch` -> `save`) for both agent and tool configuration.
- Use `tool run` for direct tool behavior checks before wiring complex tool chains.
- Defer adding direct `DSSLLM*` service commands until `dku-skill` service coverage is explicit.

### Tile Rollout Order (Context-Safe Mode)

When using docs directly, work in this fixed sequence:

1. `07-concepts.md` + `01-dss-client.md`
2. `03-recipes.md` + `08-datasets.md`
3. `04-webapps.md`
4. `05-agents-and-tools.md`
5. `10-llm-mesh.md`
6. `11-plugins.md`
7. `09-scenarios.md` + `06-test-strategy.md`

## Commands

Use the staged wrapper from repo root:

```bash
PYTHONPATH=src python -m dku_skill.cli ping
PYTHONPATH=src python -m dku_skill.cli projects list
PYTHONPATH=src python -m dku_skill.cli library list --project DSS_DEV
PYTHONPATH=src python -m dku_skill.cli recipe create-python --project DSS_DEV --name my_recipe --input input_ds --output-dataset output_ds --connection filesystem_managed --script-file /tmp/recipe.py
PYTHONPATH=src python -m dku_skill.cli webapp patch --project DSS_DEV --webapp my_webapp --patch-file /tmp/webapp_patch.json
PYTHONPATH=src python -m dku_skill.cli webapp request --project DSS_DEV --webapp my_webapp --method POST --path /query --payload '{"message":"Hello"}'
PYTHONPATH=src python -m dku_skill.cli webapp smoke --project DSS_DEV --webapp my_webapp --path /query
PYTHONPATH=src python -m dku_skill.cli agent query --project DSS_DEV --agent my_agent --message "health check"
PYTHONPATH=src python -m dku_skill.cli agent list-llms --project DSS_DEV --only-agent-ids
PYTHONPATH=src python -m dku_skill.cli agent list-versions --project DSS_DEV --agent my_agent
PYTHONPATH=src python -m dku_skill.cli agent get-version-settings --project DSS_DEV --agent my_agent --version-id v1
PYTHONPATH=src python -m dku_skill.cli agent set-version-llm --project DSS_DEV --agent my_agent --version-id v1 --llm-id agent:llm-local
PYTHONPATH=src python -m dku_skill.cli agent add-tool-to-version --project DSS_DEV --agent my_agent --version-id v1 --tool-id tool_1
PYTHONPATH=src python -m dku_skill.cli scenario run-and-wait --project DSS_DEV --scenario scenario1
PYTHONPATH=src python -m dku_skill.cli plugin list --project DSS_DEV
PYTHONPATH=src python -m dku_skill.cli plugin get --project DSS_DEV --plugin-id plugin_x
PYTHONPATH=src python -m dku_skill.cli plugin install-store --project DSS_DEV --plugin-id my-plugin-id --apply
PYTHONPATH=src python -m dku_skill.cli plugin settings patch --project DSS_DEV --plugin-id plugin_x --patch-json '{"label":"updated"}' --apply
PYTHONPATH=src python -m dku_skill.cli plugin files put --project DSS_DEV --plugin-id plugin_x --path /plugin.py --content 'print(\"hello\")' --apply
PYTHONPATH=src python -m dku_skill.cli plugin code-env create --project DSS_DEV --plugin-id plugin_x --python-interpreter python3.11 --conda
PYTHONPATH=src python -m dku_skill.cli plugin update zip --project DSS_DEV --plugin-id plugin_x --archive-file /tmp/plugin.zip --apply
```

## Final Reporting

The final response must include:

- DSS target used and project scope.
- assets inspected for read/write safety.
- assets changed with operation mode (`dry-run`/`applied`) and diff summary.
- local tests + DSS/API checks run.
- failures, if any.
- rollback guidance and next safe action if writes were applied.
