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

## Example commands

```bash
PYTHONPATH=src .venv/bin/python -m dku_skill.cli ping
PYTHONPATH=src .venv/bin/python -m dku_skill.cli projects list
PYTHONPATH=src .venv/bin/python -m dku_skill.cli library list --project DSS_DEV
PYTHONPATH=src .venv/bin/python -m dku_skill.cli recipe read --project DSS_DEV --recipe my_recipe
PYTHONPATH=src .venv/bin/python -m dku_skill.cli webapp smoke --project DSS_DEV --webapp my_webapp
PYTHONPATH=src .venv/bin/python -m dku_skill.cli scenario run-and-wait --project DSS_DEV --scenario scenario1
``` 

## Local test commands

```bash
cd _bootstrap
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests/unit -t .
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests/integration -t .
```

The integration suite is scaffolded to skip unless a live DSS target is configured and explicitly enabled.
