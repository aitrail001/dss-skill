# Implementation Plan: Codex Skill for Dataiku DSS via Local `DSSClient`

## Document status

- Version: 1.0
- Intended use: execution plan for Codex
- Assumption: repo is empty or near-empty and will be used to build the skill from scratch
- Baseline mode: staged bootstrap, then normal iterative development

---

## 1. Success definition

At the end of this plan, the repo must contain:

- a repo-scoped Codex skill under `.agents/skills/dataiku-dss-dev/`,
- a root `AGENTS.md`,
- a project `.codex/config.toml`,
- a local Python package under `src/dku_skill/`,
- a gitignored `config/dss.toml` with committed example config,
- local unit tests,
- integration/E2E scaffolding,
- a stable CLI that Codex can call to manage DSS assets.

The skill is successful when Codex can use it to:

1. create and update Python recipes,
2. edit and test existing code webapps,
3. create and update agents and tools,
4. run local and DSS-driven tests,
5. report what changed and whether it passed.

---

## 2. Delivery strategy

Use **two passes**:

### Pass A — bootstrap
Create everything in a writable staging folder because `.agents/` and `.codex/` may be protected read-only under the default Codex sandbox.

### Pass B — install
Move reviewed files into their final repo paths.

This avoids the most common bootstrap failure: Codex getting blocked when it tries to write the skill or config files into protected paths.

---

## 3. Phase-by-phase plan

## Phase 0 — Preflight

### Objectives
- verify local Python version,
- verify Codex mode supports file writes,
- verify network access strategy,
- define the DSS target config shape,
- choose a staging directory.

### Tasks
- Create `_bootstrap/` as the writable staging folder.
- Create `.gitignore` entries for:
  - `config/dss.toml`
  - `.venv/`
  - `.pytest_cache/`
  - `playwright-report/`
  - `test-results/`
- Decide the repo package manager and Python toolchain.
- Decide whether to use `venv`, `uv`, or Poetry.
- Decide the live DSS test project key.

### Acceptance criteria
- `_bootstrap/` exists.
- The repo has a clear target DSS dev/test project.
- The operator understands that `.agents/` and `.codex/` may require approval or manual copy later.

---

## Phase 1 — Bootstrap the Python package skeleton

### Objectives
Create the local control package and test harness skeleton.

### Tasks
Create these files under `_bootstrap/` first:

```text
_bootstrap/
├─ src/dku_skill/
│  ├─ __init__.py
│  ├─ cli.py
│  ├─ config.py
│  ├─ client.py
│  ├─ diffing.py
│  ├─ patching.py
│  ├─ errors.py
│  ├─ models.py
│  └─ services/
│     ├─ __init__.py
│     ├─ libraries.py
│     ├─ recipes.py
│     ├─ webapps.py
│     ├─ agents.py
│     ├─ tools.py
│     └─ scenarios.py
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  └─ e2e/
├─ pyproject.toml
└─ README.md
```

### Implementation requirements
- Use typed Python.
- Add a console script entry point such as `dku-skill`.
- Add dependencies:
  - `dataiku-api-client`
  - `pytest`
  - optional lint/test extras
  - optional `pytest-playwright`

### Acceptance criteria
- `python -m pytest tests/unit -q` runs, even if only with initial placeholder tests.
- `python -m dku_skill.cli --help` or `dku-skill --help` works.

---

## Phase 2 — Implement config + client

### Objectives
Make the wrapper able to connect to DSS deterministically.

### Tasks
- Implement `DSSConfig` model in `models.py`.
- Implement `load_config()` in `config.py`.
- Support:
  - repo `config/dss.toml`,
  - env overrides,
  - optional fallback to `~/.dataiku/.config.json`.
- Implement `get_client()` in `client.py`.
- Add explicit TLS handling:
  - default verify on,
  - optional `insecure_tls=True` only via config.

### Tests
- unit tests for:
  - missing config,
  - env override precedence,
  - TLS flag logic,
  - invalid config validation.

### Acceptance criteria
- `dku-skill ping` can connect to the remote DSS.
- `dku-skill projects list` returns project keys or summaries.

---

## Phase 3 — Implement read-only DSS services

### Objectives
Give Codex safe inspection primitives before writes.

### Tasks
Implement read-only methods for:

- libraries:
  - `list`
  - `read`
- recipes:
  - `get_payload`
  - `status`
- webapps:
  - `list_webapps`
  - `get_raw_settings`
  - `get_state`
- agents:
  - `list_agents`
  - `get_raw_settings`
- tools:
  - `list_tools`
  - `get_tool_descriptor`
- scenarios:
  - `get_scenario`
  - `last_run` or equivalent summary helper

### Tests
- mock-based unit tests,
- optional integration tests against a live DSS project.

### Acceptance criteria
- Codex can inspect current DSS state without making changes.
- CLI returns structured JSON suitable for Codex reasoning.

---

## Phase 4 — Implement write paths for project libraries and recipes

### Objectives
Enable the first high-value developer flow: shared Python logic + Python recipes.

### Tasks
Implement:

#### Libraries
- `write`
- `delete`
- optional rename/create folder

#### Recipes
- `create_python_recipe`
- `set_payload`
- `save`
- `run`
- `status`

### Design rules
- Every write path must support `--dry-run`.
- Read current state before write.
- Generate a local diff before save.
- Keep business logic in project library files whenever possible.

### Tests
- unit tests for:
  - dry-run no-write behavior,
  - diff preview,
  - patching logic.
- integration tests:
  - create a recipe,
  - update recipe payload,
  - run recipe,
  - assert output success.

### Acceptance criteria
- Codex can create a Python recipe through the wrapper.
- Codex can update recipe code and re-run it.
- Codex can produce a useful failure report when recipe validation or execution fails.

---

## Phase 5 — Implement scenario support

### Objectives
Use DSS-native repeatable runs for integration/E2E checks.

### Tasks
- Implement `run_and_wait`.
- Implement scenario summary formatting:
  - start time,
  - end time,
  - status,
  - failing steps if available.
- Allow `--params-file` or JSON inline params.

### Why here
Once recipe writes work, the next stable test layer is a project scenario that does setup/build/assert logic.

### Acceptance criteria
- `dku-skill scenario run-and-wait --project ... --scenario ...` works.
- Codex can use scenario output as acceptance evidence.

---

## Phase 6 — Implement webapp support

### Objectives
Support the second major asset type: existing code webapps.

### Tasks
Implement:
- `webapp list`
- `webapp get`
- `webapp patch`
- `webapp restart`
- `webapp smoke`

### Design rules
- v1 edits existing webapps only.
- Use `get_settings().get_raw()` -> deep merge -> `save()`.
- Never overwrite the entire raw settings dict without preserving unrelated fields.
- Support a backend smoke path such as `/health`, `/ping`, or a configured headless route.

### Tests
- unit tests for deep merge.
- integration test:
  - fetch webapp,
  - patch a small setting or source snippet,
  - save,
  - restart,
  - smoke-test backend.

### Optional
- create a Playwright scaffold under `tests/e2e/webui/`.

### Acceptance criteria
- Codex can update an existing standard webapp and verify it is alive.
- API smoke tests are usable without browser automation.

---

## Phase 7 — Implement agents + tools support

### Objectives
Support the third major asset type: agents and agent tools.

### Tasks
Implement:
- `agent list`
- `agent create`
- `agent get`
- `agent patch`
- `agent query`

Implement tool support:
- `tool list`
- `tool create`
- `tool get`
- `tool patch`
- `tool run`

### Design rules
- Support at least:
  - `PYTHON_AGENT`
  - `TOOLS_USING_AGENT`
  - `STRUCTURED_AGENT`
- Use raw-settings patching for agents and tools.
- Use smoke queries after meaningful behavior changes.
- Validate code-agent Python environment assumptions.

### Tests
- unit tests for raw-patch behavior,
- integration tests for:
  - creating or patching an agent,
  - querying agent via `as_llm()`,
  - creating or patching a tool,
  - running tool directly.

### Acceptance criteria
- Codex can create or patch an agent and run a smoke query.
- Codex can create or patch a tool and execute it directly.

---

## Phase 8 — Create the Codex skill and repo instructions

### Objectives
Make Codex itself aware of the DSS workflow.

### Tasks
Create, in staging first:
- `_bootstrap/.agents/skills/dataiku-dss-dev/SKILL.md`
- `_bootstrap/.agents/skills/dataiku-dss-dev/references/*`
- `_bootstrap/AGENTS.md`
- `_bootstrap/.codex/config.toml`

### `SKILL.md` must include
- YAML front matter with `name` and `description`,
- when the skill should trigger,
- required workflow,
- preference for project-library logic,
- API-first testing policy,
- reporting format.

### `AGENTS.md` must include
- always use the Dataiku skill for DSS work,
- never commit secrets,
- prefer read-before-write,
- standard test commands,
- required final report structure.

### `.codex/config.toml` must include
- `approval_policy = "on-request"`
- `sandbox_mode = "workspace-write"`
- `[sandbox_workspace_write]`
- `network_access = true`

### Acceptance criteria
- The staged skill package is complete.
- The staged config is valid TOML.
- The staged AGENTS.md is concise and useful.

---

## Phase 9 — Install staged files into final paths

### Objectives
Move the staged skill/config files into their final repo locations.

### Tasks
- Copy `_bootstrap/.agents/...` -> `.agents/...`
- Copy `_bootstrap/.codex/...` -> `.codex/...`
- Copy `_bootstrap/AGENTS.md` -> `AGENTS.md`
- Copy `_bootstrap/src/...` -> `src/...`
- Copy `_bootstrap/tests/...` -> `tests/...`
- Copy `_bootstrap/pyproject.toml` -> `pyproject.toml`

### Operational note
This may require approval or a manual copy step because `.agents/` and `.codex/` can be protected in the default sandbox.

### Acceptance criteria
- Final repo structure matches the design.
- Codex can discover `AGENTS.md`.
- Codex can discover the skill metadata.

---

## Phase 10 — Local test hardening

### Objectives
Make the local developer loop stable.

### Tasks
- Add lint configuration.
- Add formatting configuration.
- Add `pytest` markers:
  - `unit`
  - `integration`
  - `e2e`
- Add helper fixtures for temp files and mock DSS objects.
- Add a smoke script or Makefile targets if desired.

### Acceptance criteria
- Local unit tests pass without DSS access.
- Integration tests are clearly opt-in.
- E2E tests are clearly opt-in.

---

## Phase 11 — Live DSS validation

### Objectives
Prove that the wrapper and skill work against a real DSS test project.

### Validation checklist
- `dku-skill ping`
- `dku-skill projects list`
- library read/write round trip
- create Python recipe
- update recipe payload
- run recipe
- run test scenario
- patch existing webapp
- restart webapp backend
- smoke test webapp
- create or patch agent
- smoke query agent
- create or patch tool
- run tool

### Acceptance criteria
- Each workflow succeeds against the test project.
- Failures are reported cleanly when intentionally induced.

---

## Phase 12 — Prompt hardening and docs polish

### Objectives
Make the skill usable by future Codex sessions with minimal setup.

### Tasks
- refine `SKILL.md` description so it triggers reliably,
- keep `AGENTS.md` short,
- improve `references/` clarity,
- add README examples,
- add sample operator commands,
- add rollback examples.

### Acceptance criteria
- Another engineer can clone the repo, add `config/dss.toml`, and use Codex to evolve DSS assets.

---

## 4. Testing gates

## Gate A — local unit gate
Must pass before any live DSS mutation:
- config tests,
- patch helper tests,
- service-layer pure logic tests.

## Gate B — live integration gate
Must pass before accepting recipe/webapp/agent workflow changes:
- target live test project only,
- use dry-run where possible,
- store before/after snapshots.

## Gate C — E2E gate
Only when required:
- scenario-based recipe E2E,
- API smoke for webapps,
- Playwright only when UI behavior matters.

---

## 5. Risks and mitigations

### Risk 1 — Codex cannot write into `.agents/` or `.codex/`
**Mitigation:** staged bootstrap under `_bootstrap/`, then copy/install.

### Risk 2 — recipe/webapp/agent schemas are more complex than expected
**Mitigation:** prefer raw-settings patching over brittle hand-built schemas.

### Risk 3 — flaky browser tests
**Mitigation:** use API-first smoke tests; reserve Playwright for actual browser requirements.

### Risk 4 — excessive DSS permissions
**Mitigation:** use project-level API keys wherever possible.

### Risk 5 — behavior divergence between local logic and DSS runtime
**Mitigation:** keep logic in project libraries and validate via scenario-based integration runs.

---

## 6. Definition of done

The implementation is done when:

- the staged and final repo layouts both exist,
- the CLI connects to DSS,
- recipe, webapp, agent, and tool flows are operational,
- tests are split into local unit / live integration / E2E,
- the skill and AGENTS files are installed,
- the operator can give Codex one prompt and get useful DSS development behavior end-to-end.

---

## 7. Recommended operator workflow

1. Start Codex in the repo.
2. Give the bootstrap prompt from the prompt file.
3. Let Codex scaffold into `_bootstrap/`.
4. Review staged files.
5. Approve or manually copy them into final paths.
6. Add `config/dss.toml`.
7. Run local unit tests.
8. Run live DSS smoke workflows on the test project.
9. Iterate with Codex using the installed skill.

---

## 8. Post-v1 backlog

- add agent evaluation workflow support,
- add richer dataset assertions,
- add snapshot-based rollback commands,
- add richer webapp Playwright fixtures,
- add CI jobs for unit tests,
- add optional multi-profile DSS support,
- add richer scenario result parsing.