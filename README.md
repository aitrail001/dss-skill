# Dataiku DSS Codex Bootstrap

This staged bootstrap contains a repo-scoped Codex skill plus a local Python wrapper package for working with a remote Dataiku DSS instance through `dataikuapi.DSSClient`.

## Layout

- `.agents/skills/dataiku-dss-dev/`: Codex skill instructions, references, and a helper launcher.
- `.codex/config.toml`: repo-local Codex sandbox policy.
- `config/dss.toml.example`: example DSS connection config. Commit this, not `config/dss.toml`.
- `src/dku_skill/`: local wrapper package and CLI.
- `tests/unit/`: local-only tests.
- `tests/integration/`: live DSS scaffolding.
- `tests/e2e/`: optional browser E2E scaffolding.

## Runtime model

- Reusable Python logic should live in DSS project libraries where possible.
- The local package is the only layer that should talk to `dataikuapi`.
- Mutating commands default to dry-run. Use `--apply` to perform remote writes.
- Webapp verification is API-first. Browser E2E is optional.
- Recipe creation is safe by default: it will not overwrite existing recipes unless explicitly requested.
- Webapp creation is best-effort: some DSS builds expose `POST` on the webapp collection and some do not. When unsupported, the command reports what to do instead.

## Example commands

```bash
PYTHONPATH=src .venv/bin/python -m dku_skill.cli ping
PYTHONPATH=src .venv/bin/python -m dku_skill.cli projects list
PYTHONPATH=src .venv/bin/python -m dku_skill.cli library list --project DSS_DEV
PYTHONPATH=src .venv/bin/python -m dku_skill.cli dataset list --project DSS_DEV
PYTHONPATH=src .venv/bin/python -m dku_skill.cli dataset get --project DSS_DEV --dataset raw_events
PYTHONPATH=src .venv/bin/python -m dku_skill.cli dataset settings patch --project DSS_DEV --dataset raw_events --settings-json '{"description":"updated via dku-skill"}'
PYTHONPATH=src .venv/bin/python -m dku_skill.cli dataset build --project DSS_DEV --dataset raw_events
PYTHONPATH=src .venv/bin/python -m dku_skill.cli recipe read --project DSS_DEV --recipe my_recipe
PYTHONPATH=src .venv/bin/python -m dku_skill.cli recipe create-python --project DSS_DEV --name my_recipe --input in_ds --output-dataset out_ds --connection fs --script-file recipe.py
PYTHONPATH=src .venv/bin/python -m dku_skill.cli webapp smoke --project DSS_DEV --webapp my_webapp
PYTHONPATH=src .venv/bin/python -m dku_skill.cli webapp state --project DSS_DEV --webapp my_webapp
PYTHONPATH=src .venv/bin/python -m dku_skill.cli webapp stop --project DSS_DEV --webapp my_webapp --apply
PYTHONPATH=src .venv/bin/python -m dku_skill.cli webapp restart --project DSS_DEV --webapp my_webapp --apply
PYTHONPATH=src .venv/bin/python -m dku_skill.cli webapp backend --project DSS_DEV --webapp my_webapp
PYTHONPATH=src .venv/bin/python -m dku_skill.cli webapp request --project DSS_DEV --webapp my_webapp --method POST --path /query --payload-json '{"message":"ping"}' --apply
PYTHONPATH=src .venv/bin/python -m dku_skill.cli scenario run-and-wait --project DSS_DEV --scenario scenario1 --params-json '{"param":"value"}'
PYTHONPATH=src .venv/bin/python -m dku_skill.cli agent create --project DSS_DEV --type TOOLS_USING_AGENT --name support_agent --plugin-agent-type MyPlugin --apply
PYTHONPATH=src .venv/bin/python -m dku_skill.cli agent status --project DSS_DEV --agent support_agent
PYTHONPATH=src .venv/bin/python -m dku_skill.cli agent wake-up --project DSS_DEV --agent support_agent
PYTHONPATH=src .venv/bin/python -m dku_skill.cli plugin list --project DSS_DEV
PYTHONPATH=src .venv/bin/python -m dku_skill.cli plugin get --project DSS_DEV --plugin-id plugin_x
PYTHONPATH=src .venv/bin/python -m dku_skill.cli plugin install-store --project DSS_DEV --plugin-id my-plugin-id --apply
PYTHONPATH=src .venv/bin/python -m dku_skill.cli plugin settings patch --project DSS_DEV --plugin-id plugin_x --patch-json '{"label":"updated"}'
PYTHONPATH=src .venv/bin/python -m dku_skill.cli plugin files list --project DSS_DEV --plugin-id plugin_x
PYTHONPATH=src .venv/bin/python -m dku_skill.cli tool run --project DSS_DEV --tool my_tool --input "parse issue" --context-json '{"locale":"en"}' --memory-fragment-json '{"session":"cli-check"}'
PYTHONPATH=src .venv/bin/python -m dku_skill.cli tool run --project DSS_DEV --tool my_tool --input "parse issue" --context-json '{"locale":"en"}'
PYTHONPATH=src .venv/bin/python -m dku_skill.cli tool describe --project DSS_DEV --tool my_tool --input "parse issue" --descriptor-json '{"name":"parse_issue"}'
PYTHONPATH=src .venv/bin/python -m dku_skill.cli tool delete --project DSS_DEV --tool my_tool --apply
```

## Local test commands

```bash
PYTHONPATH=src .venv/bin/pytest tests/unit
DKU_LIVE_DSS=1 PYTHONPATH=src .venv/bin/pytest -m "integration and e2e" tests/integration
```

Use mutation/run flags intentionally:

```bash
DKU_LIVE_DSS=1 \
DKU_DSS_ALLOW_MUTATIONS=1 \
DKU_DSS_ALLOW_RUNS=1 \
PYTHONPATH=src .venv/bin/pytest -m "integration and e2e" tests/integration
```

Integration and e2e commands are intended for dedicated non-production test projects.

## New environment install and setup

1. Clone the repo and enter it:

```bash
git clone git@github.com-aitrail001/dss-skill.git
cd dss-skill
```

2. Use Python 3.13 and create a virtualenv:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
```

3. Install the wrapper package and dev dependencies:

```bash
pip install -U pip
pip install -e .
pip install -e .[dev]
```

4. Create a runtime config from the example and set credentials:

```bash
cp config/dss.toml.example config/dss.toml
```

Edit `config/dss.toml` and set:

- `dss.host`: your DSS base URL.
- `dss.api_key`: a project-level API key.
- `dss.insecure_tls` only if required by your TLS setup.

5. Optional: use environment overrides instead of editing files:

```bash
export DKU_DSS_HOST=https://your-dss.example
export DKU_DSS_API_KEY=...
export DKU_DSS_PROJECT_KEY=DSS_DEV
```

6. Verify installation and connection:

```bash
dku-skill ping
```

7. Install repo-scoped skill files once (if you are in a `_bootstrap`-only scaffold):

```bash
mkdir -p .agents/skills/dataiku-dss-dev .codex
cp -R _bootstrap/.agents/skills/dataiku-dss-dev/. .agents/skills/dataiku-dss-dev/
cp _bootstrap/.codex/config.toml .codex/config.toml
```

8. (Optional) run local checks:

```bash
pytest tests/unit
```
