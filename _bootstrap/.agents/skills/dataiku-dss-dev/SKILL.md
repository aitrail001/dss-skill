---
name: dataiku-dss-dev
description: Develop and test Dataiku DSS project assets through the local `dku-skill` wrapper around `dataikuapi.DSSClient`.
---

# Dataiku DSS Dev Skill

Use this skill when the task touches Dataiku DSS assets such as project libraries, Python recipes, code webapps, agents, agent tools, or DSS-backed test flows.

## Trigger Conditions

- The user asks to inspect, create, edit, test, or validate Dataiku DSS assets.
- The task mentions DSS projects, recipes, webapps, agents, tools, scenarios, or project libraries.
- The task needs remote DSS state as the source of truth.

## Operating Rules

- Resolve the DSS target from `config/dss.toml` first. Use env overrides only when needed.
- Prefer project-level API keys and never store secrets in committed files.
- Keep reusable Python logic in project libraries when possible.
- For mutating actions, inspect the current DSS object first, compute a diff, and default to dry-run.
- For webapps, v1 edits existing webapps only.
- For agents and tools, read raw settings, patch them, then save.
- For scenario runs, avoid implicit targets: require `--scenario` or `defaults.scenario_id`.
- For dataset changes, treat dependency impact (upstream/downstream) as a first-class risk.
- Prefer API-first verification. Browser E2E is optional scaffolding, not the default first check.

## Mandatory Workflow

1. Resolve DSS target from config.
2. Inspect the current DSS state for the specific project object before proposing writes.
3. Prefer project-library changes for reusable logic.
4. Run local tests before remote writes when possible.
5. After writes, run the relevant DSS/API checks:
   - recipes: recipe run and/or scenario run
   - datasets: validate changed dataset outputs through recipe/scenario run checks before broader publish
   - webapps: backend restart plus smoke path; prefer headless API checks first:
     - `dku-skill webapp request --webapp <id> --method POST --path /query --payload '{"message":"..."}'`
     - `dku-skill webapp smoke --webapp <id> --path /query`
   - scenarios: `dku-skill scenario run-and-wait --project ... --scenario ...` and inspect `project_key`, `scenario_id`, `run_id`, `outcome`
   - agents: API smoke query
   - tools: direct tool run
6. Report:
   - changed DSS assets
   - local tests run
   - remote DSS/API checks run
   - failures or unresolved risks
   - rollback guidance
7. Reaffirm project scope and dependency impact before every write:
   - mutating commands must include explicit `--project`.
   - inspect flow impact (inputs/outputs) before recipe, dataset, webapp, agent, or tool mutations.
   - use read-before-write and dry-run by default.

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
```

## Final Reporting

The final response must include:

- DSS target used
- DSS objects inspected
- DSS objects changed
- whether writes were dry-run or applied
- local tests run
- DSS/API checks run
- failure summary, if any
- rollback guidance
