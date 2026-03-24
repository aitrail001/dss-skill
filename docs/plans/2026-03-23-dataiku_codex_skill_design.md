# Design Doc: Codex Skill for Dataiku DSS via Local `DSSClient`

## Document status

- Version: 1.0
- Target audience: repository owner building the skill with Codex
- Primary runtime: local Python package using `dataikuapi.DSSClient`
- Codex target: repo-scoped skill under `.agents/skills/`
- DSS target: remote Dataiku DSS instance
- Scope baseline: DSS 14 / Dataiku Developer Guide latest pages verified March 23, 2026

---

## 1. Purpose

Build a **repo-scoped Codex skill** that lets Codex develop and maintain Dataiku DSS assets by calling a **local Python control package** which uses `dataikuapi.DSSClient` to communicate with a remote DSS server.

The skill must support:

1. connecting to remote DSS from local code using a URL and API key stored in config,
2. reading and mutating DSS project assets,
3. creating and editing:
   - project-library Python code,
   - Python recipes,
   - existing code webapps,
   - visual agents,
   - structured agents,
   - code agents,
   - agent tools,
4. running local lint/unit checks,
5. running DSS-side integration and E2E checks,
6. enabling an iterative Codex workflow where Codex can implement code, push it to DSS, test it, and report results.

---

## 2. Why this design

The public Dataiku Python client is the recommended programmatic path for interacting with DSS, and `DSSClient` is the entry point for the external API client. Codex skills are a directory with `SKILL.md` plus optional `scripts/` and `references/`, and Codex uses `AGENTS.md` for durable repo instructions. A project-scoped `.codex/config.toml` is the right place to enable a workspace sandbox with outbound network access so local commands can reach the remote DSS instance.[^1][^2][^3][^4][^5]

This leads to a clean split:

- **Codex skill** = when to act, workflow, guardrails, reporting
- **Local Python package** = how to call DSS reliably
- **Remote DSS** = source of truth for project assets and execution

---

## 3. Goals

### 3.1 Functional goals

- Connect to remote DSS with local `dataikuapi.DSSClient`.
- Read and write Dataiku project library files.
- Create and edit Python recipes.
- Edit and restart existing standard webapps.
- Create and edit project agents and agent tools.
- Run local tests and DSS-driven test workflows.
- Produce repeatable CLI commands that Codex can call.

### 3.2 Quality goals

- Safe by default.
- Read-before-write.
- Explicit project targeting.
- Dry-run support for write actions.
- Clear rollback guidance.
- API-first testing.
- Browser E2E only where browser behavior is part of the requirement.

---

## 4. Non-goals for v1

- No DSS-hosted MCP server.
- No direct raw REST calls unless the Python client clearly lacks the needed method.
- No production-first deployment workflow.
- No undocumented DSS APIs.
- No assumption that new webapp creation is supported through a documented Python-client method in the wrapper; **v1 edits existing webapps**.
- No cross-instance orchestration or multi-DSS tenancy in the first version.

---

## 5. Key documented constraints

### 5.1 Dataiku client model

Dataiku documents `dataikuapi.DSSClient(host, api_key, ...)` as the entry point for external DSS API usage, and documents that the Python client is the recommended way to programmatically interact with Dataiku.[^1][^6]

### 5.2 API key scoping

Dataiku documents project-level API keys with project-scoped permissions such as `READ_CONF`; project-level keys are limited to project content. Use project-level keys by default for this skill whenever possible.[^7][^8]

### 5.3 Codex repo customization

Codex documents:
- repo-scoped `.codex/config.toml`,
- repo and directory `AGENTS.md`,
- skills as `.agents/skills/<skill-name>/SKILL.md` with optional scripts and references.[^2][^3][^4]

### 5.4 Codex sandbox/network

Codex CLI / IDE default to no network access in `workspace-write` unless enabled. A DSS client wrapper requires outbound network access to reach the remote DSS instance.[^5]

### 5.5 Codex protected paths

In default `workspace-write`, existing `.agents/` and `.codex/` directories are protected as read-only. This matters during bootstrap because the skill itself lives under `.agents/skills/` and the project config lives under `.codex/`.[^5]

### 5.6 Project-library testability

Dataiku explicitly recommends centralizing reusable code in project libraries and unit-testing it with `pytest`. This is the preferred home for business logic that recipes or code agents call.[^9][^10]

### 5.7 Recipe creation/editing model

Dataiku documents:
- `project.new_recipe("python")`,
- `with_input(...)`,
- `with_new_output_dataset(...)`,
- `with_script(...)`,
- `create()`,
- `recipe.run()`,
- `recipe.get_settings()`,
- `settings.get_payload()`,
- `settings.set_payload(...)`,
- `settings.save()`,
- `recipe.get_status()`.[^11][^12]

### 5.8 Webapp control model

Dataiku documents:
- `project.list_webapps()`,
- `get_settings()`,
- `get_raw()`,
- `save()`,
- `start_or_restart_backend()`,
- `get_backend_client()`.

It also documents that standard webapps are built from HTML/CSS/JavaScript and that DSS 14 supports FastAPI in addition to Flask for webapp development.[^13][^14][^15]

### 5.9 Agents and tools model

Dataiku documents:
- `project.list_agents()`,
- `project.get_agent(...)`,
- `project.create_agent(name, type, ...)`,
- supported types including `PYTHON_AGENT`, `PLUGIN_AGENT`, `TOOLS_USING_AGENT`, `STRUCTURED_AGENT`,
- `agent.as_llm()`,
- `agent.get_settings()`,
- `settings.get_raw()`,
- `settings.save()`,
- `project.list_agent_tools()`,
- `project.get_agent_tool(...)`,
- `project.new_agent_tool(...)`,
- `tool.run(...)`.[^16][^17][^18]

### 5.10 Scenario execution model

Dataiku documents `scenario.run_and_wait(...)` and `scenario.run(...)`; scenarios are the clean DSS-native primitive for repeatable remote build/test flows.[^19]

### 5.11 Code-agent environment requirement

Dataiku documents that code agents require a Python 3.10+ code environment.[^20]

### 5.12 Webapp testing choice

Dataiku documents headless API patterns from webapp backends, which is why API-first testing is preferred. Playwright documents both API testing and browser E2E, and recommends the Pytest plugin for Python E2E workflows.[^21][^22][^23]

---

## 6. Architectural decision

## Decision

Implement a **local control package + Codex skill**.

### Components

1. **Codex skill**
   - path: `.agents/skills/dataiku-dss-dev/`
   - files:
     - `SKILL.md`
     - `references/*.md`
     - optional helper scripts

2. **Repo instruction file**
   - path: `AGENTS.md`

3. **Local DSS wrapper package**
   - path: `src/dku_skill/`
   - responsibilities:
     - config loading,
     - client construction,
     - DSS operations,
     - local diff/dry-run support,
     - tests.

4. **Optional CLI**
   - path: `src/dku_skill/cli.py`
   - purpose:
     - stable shell entrypoint for Codex,
     - easier automation and testing,
     - easier error handling.

5. **Config**
   - path: `config/dss.toml`
   - not committed
   - stores DSS URL, API key, project defaults, scenario names, TLS settings.

---

## 7. Repository layout

```text
repo/
├─ .agents/
│  └─ skills/
│     └─ dataiku-dss-dev/
│        ├─ SKILL.md
│        ├─ references/
│        │  ├─ 00-doc-index.md
│        │  ├─ 01-dss-client.md
│        │  ├─ 02-project-libraries-and-tests.md
│        │  ├─ 03-recipes.md
│        │  ├─ 04-webapps.md
│        │  ├─ 05-agents-and-tools.md
│        │  └─ 06-test-strategy.md
│        └─ scripts/
│           └─ run_dku.py
├─ .codex/
│  └─ config.toml
├─ AGENTS.md
├─ config/
│  ├─ dss.toml.example
│  └─ dss.toml
├─ src/
│  └─ dku_skill/
│     ├─ __init__.py
│     ├─ cli.py
│     ├─ config.py
│     ├─ client.py
│     ├─ diffing.py
│     ├─ patching.py
│     ├─ errors.py
│     ├─ models.py
│     └─ services/
│        ├─ libraries.py
│        ├─ recipes.py
│        ├─ webapps.py
│        ├─ agents.py
│        ├─ tools.py
│        └─ scenarios.py
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  └─ e2e/
├─ pyproject.toml
└─ README.md
```

---

## 8. Bootstrap strategy for Codex

Because Codex documents `.agents/` and `.codex/` as protected read-only paths in the default `workspace-write` sandbox, the first bootstrap run must assume one of these two patterns:[^5]

### Option A — staged bootstrap (recommended)

1. Ask Codex to scaffold the repo under a writable staging folder like `_bootstrap/`.
2. Ask Codex to produce a final installation diff.
3. Either:
   - approve the copy/move into `.agents/` and `.codex/`, or
   - manually copy files after review.

### Option B — relaxed bootstrap

Start Codex in a mode that allows the required writes and network access, only for the initial scaffold step, then revert to safer defaults.

### Recommended operational rule

Use **Option A** in normal development. It is easier to review and safer.

---

## 9. Configuration design

## 9.1 Repo config file

Use `config/dss.toml`:

```toml
[default]
url = "https://dss.example.com"
api_key = "REPLACE_ME"
project_key = "MYPROJECT"
verify_tls = true
insecure_tls = false

[defaults]
test_scenario = "ai_skill_test_and_build"
webapp_smoke_path = "/health"
agent_smoke_prompt = "Respond with the word OK and your active tool names."

[pytest]
markers = ["integration", "e2e"]

[playwright]
enabled = false
base_url = ""
headed = false
browser = "chromium"
```

## 9.2 Loader precedence

1. environment variables,
2. repo `config/dss.toml`,
3. optional fallback to `~/.dataiku/.config.json`,
4. fail with a clear error if unresolved.

## 9.3 Security rules

- Never commit `config/dss.toml`.
- Commit only `config/dss.toml.example`.
- Prefer project-level keys.
- Do not silently disable TLS verification.
- Require explicit opt-in for `insecure_tls`.

---

## 10. Local package design

## 10.1 `config.py`

Responsibilities:
- parse TOML,
- merge env overrides,
- validate required fields,
- normalize TLS settings,
- expose a typed config object.

### Public API

```python
def load_config(profile: str = "default") -> DSSConfig: ...
```

## 10.2 `client.py`

Responsibilities:
- construct `dataikuapi.DSSClient`,
- centralize auth, timeout, TLS behavior,
- expose a single reusable client factory.

### Public API

```python
def get_client(profile: str = "default") -> dataikuapi.DSSClient: ...
```

## 10.3 `patching.py`

Responsibilities:
- deep merge of raw DSS settings dicts,
- preserve fields not explicitly changed,
- support JSON/YAML patch preview.

### Public API

```python
def deep_merge_dict(base: dict, patch: dict) -> dict: ...
```

## 10.4 `diffing.py`

Responsibilities:
- preview text changes for scripts,
- preview JSON diffs for raw settings,
- support `--dry-run`.

---

## 11. Service-layer design

## 11.1 Libraries service

### Why
Project libraries are the preferred location for shared Python logic and unit tests.[^9][^10]

### Responsibilities
- list library tree,
- read file,
- create file,
- update file,
- delete file,
- optional rename.

### Operations
- `list(project_key, path="/")`
- `read(project_key, path)`
- `write(project_key, path, content, dry_run=False)`
- `delete(project_key, path, dry_run=False)`

### Dataiku basis
`DSSLibrary` supports `list`, `get_file`, `add_file`, and library changes are done locally and remotely through the library handle.[^10]

## 11.2 Recipes service

### Responsibilities
- create Python recipe,
- read current script,
- update recipe payload,
- inspect recipe status,
- run recipe,
- optionally trigger a scenario.

### Operations
- `create_python_recipe(...)`
- `get_payload(...)`
- `set_payload(...)`
- `status(...)`
- `run(...)`

### Design rule
Keep recipe scripts thin; move transformation logic into project libraries.

## 11.3 Webapps service

### Responsibilities
- list existing webapps,
- read raw settings,
- deep-merge patch,
- save settings,
- restart backend,
- run backend smoke tests.

### Operations
- `list_webapps(project_key)`
- `get_raw_settings(project_key, webapp_id)`
- `patch_settings(project_key, webapp_id, patch, dry_run=False)`
- `restart_backend(project_key, webapp_id)`
- `smoke(project_key, webapp_id, path="/health")`

### v1 limitation
Edit existing webapps only.

## 11.4 Agents service

### Responsibilities
- list agents,
- create agents,
- read raw settings,
- patch/save settings,
- run smoke query through `as_llm()`.

### Supported types
- `PYTHON_AGENT`
- `TOOLS_USING_AGENT`
- `STRUCTURED_AGENT`

### Operations
- `list_agents(project_key)`
- `create_agent(project_key, name, type)`
- `get_raw_settings(project_key, agent_id)`
- `patch_settings(project_key, agent_id, patch, dry_run=False)`
- `query(project_key, agent_id, prompt, ...)`

### Notes
For code agents, validate that the project code environment is compatible with the Python 3.10+ requirement.

## 11.5 Tools service

### Responsibilities
- list tools,
- create tools,
- patch tool settings,
- execute tools directly.

### Operations
- `list_tools(project_key)`
- `create_tool(project_key, type, name, id_hint=None, params=None)`
- `get_tool_descriptor(project_key, tool_id)`
- `patch_tool_settings(project_key, tool_id, patch, dry_run=False)`
- `run_tool(project_key, tool_id, payload)`

## 11.6 Scenarios service

### Responsibilities
- run named scenario,
- wait for completion,
- return status and failure details.

### Operations
- `run_and_wait(project_key, scenario_id, params=None)`
- `run(project_key, scenario_id, params=None)`

---

## 12. CLI design

Use a single CLI namespace, for example `dku-skill`.

### Example commands

```bash
dku-skill ping
dku-skill projects list

dku-skill library list --project MYPROJECT --path /lib/python
dku-skill library read --project MYPROJECT --path /python/foo.py
dku-skill library write --project MYPROJECT --path /python/foo.py --from-file local.py --dry-run

dku-skill recipe create-python --project MYPROJECT --name my_recipe --input in_ds --output out_ds
dku-skill recipe read --project MYPROJECT --recipe my_recipe
dku-skill recipe write --project MYPROJECT --recipe my_recipe --from-file recipe.py --dry-run
dku-skill recipe status --project MYPROJECT --recipe my_recipe
dku-skill recipe run --project MYPROJECT --recipe my_recipe

dku-skill scenario run-and-wait --project MYPROJECT --scenario ai_skill_test_and_build

dku-skill webapp list --project MYPROJECT
dku-skill webapp get --project MYPROJECT --id ABC123
dku-skill webapp patch --project MYPROJECT --id ABC123 --patch-file patch.json --dry-run
dku-skill webapp restart --project MYPROJECT --id ABC123
dku-skill webapp smoke --project MYPROJECT --id ABC123 --path /health

dku-skill agent list --project MYPROJECT
dku-skill agent create --project MYPROJECT --name support_agent --type PYTHON_AGENT
dku-skill agent get --project MYPROJECT --id agent:xyz
dku-skill agent patch --project MYPROJECT --id agent:xyz --patch-file patch.json --dry-run
dku-skill agent query --project MYPROJECT --id agent:xyz --prompt "Say OK"

dku-skill tool list --project MYPROJECT
dku-skill tool create --project MYPROJECT --type INLINE_PYTHON --name my_tool
dku-skill tool get --project MYPROJECT --id TOOL123
dku-skill tool patch --project MYPROJECT --id TOOL123 --patch-file patch.json --dry-run
dku-skill tool run --project MYPROJECT --id TOOL123 --input-file payload.json
```

### CLI design rules

- default to JSON output for machine use,
- add `--human` for concise summaries,
- add `--dry-run` to every write path,
- return non-zero exit codes on failure,
- never echo secrets.

---

## 13. Skill design

## 13.1 `SKILL.md`

Purpose:
- tell Codex when to use the skill,
- tell Codex the safe workflow,
- direct Codex to the local CLI/package,
- require final reporting.

### Design rules for the skill

- Keep it concise.
- Mention Dataiku asset types explicitly.
- Require read-before-write.
- Prefer project libraries for reusable code.
- Prefer API-first tests.
- Require explicit test evidence in final output.

## 13.2 `references/`

These are curated summaries of official docs, not full copies.

Recommended files:
- `00-doc-index.md`
- `01-dss-client.md`
- `02-project-libraries-and-tests.md`
- `03-recipes.md`
- `04-webapps.md`
- `05-agents-and-tools.md`
- `06-test-strategy.md`

Each reference file should include:
- DSS version target,
- last verified date,
- official source URLs,
- only the methods/workflows the skill needs.

## 13.3 `AGENTS.md`

Purpose:
- repo-local policies,
- default project names,
- allowed environments,
- standard test scenario names,
- mandatory reporting format.

---

## 14. Testing design

## 14.1 Layer 1 — local unit tests

Target:
- config parsing,
- diff/patch helpers,
- service-layer logic with mocked DSS handles.

Tooling:
- `pytest`

## 14.2 Layer 2 — integration tests

Target:
- live DSS read/write flows with a test project.

Examples:
- read/write a library file,
- update recipe payload,
- restart a webapp,
- query an agent,
- execute a tool.

Tag these tests with `@pytest.mark.integration`.

## 14.3 Layer 3 — E2E tests

### Recipes
- create or refresh input dataset,
- push recipe code,
- run recipe or test scenario,
- validate output dataset.

### Webapps
Prefer API-first:
- call backend through `get_backend_client()` or exposed headless endpoint,
- verify response and status.

Use Playwright only when:
- the frontend interaction is itself the requirement,
- rendering, routing, or browser-side JS is under test.

### Agents
- smoke query via `as_llm()`,
- optional deeper evaluation workflow later.

---

## 15. Preferred testing policy

### Default policy

- **Project libraries**: local `pytest`
- **Recipes**: local lint + unit tests, then DSS run/scenario
- **Webapps**: backend/API smoke first
- **Agents**: API smoke first
- **Playwright**: only for real UI validation

### Why

Dataiku already supports headless webapp APIs, direct tool execution, recipe runs, and scenario runs. These paths are faster and less flaky than browser testing for most DSS assets.[^19][^21][^22]

---

## 16. Error handling and rollback

### Required behaviors

- All writes support `--dry-run`.
- All mutating operations capture the current remote state first.
- Text/script writes store a local backup snapshot.
- Raw-settings writes store a JSON backup snapshot.
- Final output always includes rollback guidance.

### Rollback approaches

- recipe: restore previous payload and save,
- webapp: restore previous raw settings and save,
- agent/tool: restore previous raw settings and save,
- library file: write back previous content.

---

## 17. Security model

- Project-level API keys by default.
- No secrets in source control.
- No automatic writes to production projects.
- Explicit confirmation required for destructive actions.
- No implicit `insecure_tls=True`.
- No admin-only actions in v1 unless clearly documented and intentionally enabled.

---

## 18. Recommended initial milestone

Deliver a usable v1 with:

1. config loader,
2. `DSSClient` factory,
3. library read/write,
4. recipe create/read/write/status/run,
5. scenario run-and-wait,
6. webapp get/patch/restart/smoke,
7. agent list/create/get/patch/query,
8. tool list/create/get/patch/run,
9. unit tests,
10. integration-test scaffolding,
11. Codex skill files and curated references.

---

## 19. Acceptance criteria for v1

The skill is accepted when all of the following are true:

- Codex can scaffold and maintain the wrapper package.
- Codex can use the local CLI to connect to a remote DSS.
- Codex can create a Python recipe and run it.
- Codex can edit an existing webapp and smoke-test it.
- Codex can create or patch an agent and run a smoke query.
- Codex can create or patch an agent tool and execute it.
- Codex can run local tests and DSS scenario-based tests.
- Every write path supports dry-run and rollback guidance.
- The repo contains `SKILL.md`, `AGENTS.md`, `.codex/config.toml`, `config/dss.toml.example`, and a documented bootstrap path.

---

## 20. Official sources

[^1]: Dataiku Developer Guide — The main API client: https://developer.dataiku.com/latest/concepts-and-examples/client.html
[^2]: OpenAI Codex — Skills: https://developers.openai.com/codex/skills/
[^3]: OpenAI Codex — AGENTS.md guide: https://developers.openai.com/codex/guides/agents-md/
[^4]: OpenAI Codex — Config basics: https://developers.openai.com/codex/config-basic/
[^5]: OpenAI Codex — Agent approvals & security: https://developers.openai.com/codex/agent-approvals-security/
[^6]: Dataiku Developer Guide — API Reference index: https://developer.dataiku.com/latest/api-reference/index.html
[^7]: Dataiku DSS docs — Public API Keys: https://doc.dataiku.com/dss/latest/publicapi/keys.html
[^8]: Dataiku DSS docs — REST API authorization: https://doc.dataiku.com/dss/latest/publicapi/rest.html
[^9]: Dataiku Developer Guide — Running unit tests on project libraries: https://developer.dataiku.com/latest/tutorials/devtools/project-libs-unit-tests/index.html
[^10]: Dataiku Developer Guide — Project libraries API: https://developer.dataiku.com/latest/api-reference/python/project-libraries.html
[^11]: Dataiku Developer Guide — Flow creation and management: https://developer.dataiku.com/latest/concepts-and-examples/flow.html
[^12]: Dataiku Developer Guide — Recipes API: https://developer.dataiku.com/latest/api-reference/python/recipes.html
[^13]: Dataiku Developer Guide — Webapps examples: https://developer.dataiku.com/latest/concepts-and-examples/webapps.html
[^14]: Dataiku Developer Guide — Webapps API: https://developer.dataiku.com/latest/api-reference/python/webapps.html
[^15]: Dataiku DSS docs — Standard webapps / FastAPI support: https://doc.dataiku.com/dss/latest/webapps/standard.html and https://doc.dataiku.com/dss/latest/release_notes/14.html
[^16]: Dataiku Developer Guide — Projects API: https://developer.dataiku.com/latest/api-reference/python/projects.html
[^17]: Dataiku Developer Guide — Agents API: https://developer.dataiku.com/latest/api-reference/python/agents.html
[^18]: Dataiku Developer Guide — Using agent tools with code: https://developer.dataiku.com/latest/tutorials/plugins/custom-tools/generality/index.html
[^19]: Dataiku Developer Guide — Scenarios API: https://developer.dataiku.com/latest/api-reference/python/scenarios.html
[^20]: Dataiku DSS docs — Code Agents requirements: https://doc.dataiku.com/dss/latest/agents/code-agents.html
[^21]: Dataiku Developer Guide — Creating an API endpoint from webapps: https://developer.dataiku.com/latest/tutorials/webapps/common/api/index.html
[^22]: Playwright Python — APIRequestContext / API testing: https://playwright.dev/python/docs/api/class-apirequestcontext and https://playwright.dev/docs/api-testing
[^23]: Playwright Python — Pytest plugin / intro: https://playwright.dev/python/docs/intro and https://playwright.dev/python/docs/test-runners