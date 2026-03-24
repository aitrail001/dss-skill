# Agents And Tools

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/agents.html
  - https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html
  - https://doc.dataiku.com/dss/latest/generative-ai/agents/code-agents.html
  - https://developer.dataiku.com/latest/tutorials/genai/agents-and-tools/index.html
  - https://developer.dataiku.com/latest/concepts-and-examples/agents.html

## Agent APIs to implement first

- `dataikuapi.dss.project.DSSProject.list_agents()`
- `dataikuapi.dss.project.DSSProject.get_agent(agent_id)`
- `dataikuapi.dss.project.DSSProject.create_agent(name, type, plugin_agent_type=None)`
- `agent.get_settings()`
- `settings.get_raw()`
- `settings.save()`
- `agent.as_llm()`
- `llm.new_completion()`
- `completion.with_message(message, role="user")`
- `completion.with_tool_calls([...])`
- `llm.new_completions()` (multi-query) when batching prompts
- `project.list_llms(purpose=None)`
- `settings.get_raw()` (for version read paths via `agent.get_settings()`)
- `settings.get_version_ids()`
- `settings.get_version_settings(version_id)`
- `version_settings.llm_id`
- `version_settings.tools`
- `version_settings.add_tool(tool)`
- `project.get_llm(llm_id)` for direct model-level workflows
- `completion.execute()`
- `agent.shutdown(version_id=None, force=False)` (only when intentional)
- `agent.status(version_id=None)`
- `agent.wake_up(version_id=None)`
- `agent.delete()`

## Tool APIs to implement first

- `dataikuapi.dss.project.DSSProject.list_agent_tools(include_shared=False)`
- `dataikuapi.dss.project.DSSProject.get_agent_tool(tool_id)`
- `dataikuapi.dss.project.DSSProject.new_agent_tool(type, name=None, id=None)`
- `tool.get_descriptor()`
- `tool.get_settings()`
- `settings.get_raw()`
- `settings.save()`
- `tool.run(input, context=None, subtool_name=None, memory_fragment=None, tool_validation_requests=None, tool_validation_responses=None)`
- `tool.as_langchain_structured_tool(context=None)` (if exposed by tool type)
- `tool.describe_tool_call(input, descriptor, context=None, subtool_name=None)` (if exposed)
- `dataikuapi.dss.project.DSSProject.new_agent_tool(type, ...)` with:
  - `with_knowledge_bank(kb)` when supported
  - then `create()`
- LLM completion options available through `DSSLLM` + `DSSLLMCompletionQuery`:
  - `new_completion()`
  - `with_message(...)`
  - `with_memory_fragment(...)`
  - `with_tool_calls(...)`
  - `with_tool_validation_requests(...)`
  - `with_tool_validation_response(...)`
  - `execute()`

## Supported agent types in this repo

- `PYTHON_AGENT`
- `TOOLS_USING_AGENT`
- `STRUCTURED_AGENT`
- `PLUGIN_AGENT` is documented but not yet in the generic runner flow; add explicitly only after validating required project-level LLM/tool settings.

## Recommended workflow for DSS

- Read first: list/get + `get_settings().get_raw()`.
- Patch raw settings via `deep_merge` + `save()`.
- For smoke checks, use `agent.query` and assert structured response fields.
- For tooling integration, use `tool.run(...)` and `as_llm` outputs sparingly with bounded prompts.
- Treat agents as long-running surfaces in the broader DSS AI ecosystem; avoid invasive lifecycle operations unless explicitly allowed.

## Do not do this now

- Don’t invent wrapper fields for `settings` JSON; always patch raw payload.
- Don’t call `create_agent` or `create_agent_tool` blindly when mutable project defaults are unknown.
- Don’t hardcode undocumented `tool_validation_*` assumptions.
- Don’t use browser E2E as default for agent/tool testing; API smoke calls are primary.
- Don’t assume `as_langchain_structured_tool()`/`describe_tool_call()` exist on every tool type.
- Don’t hardcode A2A payload shapes; keep A2A usage as optional manual path unless contracts are version-verified.

## Skill commands this page implies

- `dku-skill agent list-llms [--only-agent-ids] [--purpose ...]`
- `dku-skill agent list-versions --agent ...`
- `dku-skill agent get-version-settings --agent ... [--version-id ...]`
- `dku-skill agent set-version-llm --agent ... --llm-id ... [--version-id ...]`
- `dku-skill agent add-tool-to-version --agent ... --tool-id ... [--version-id ...]`
- `dku-skill agent query --tool-calls ...`

## API methods to intentionally defer

- `DSSLLM.new_embeddings()`
- `DSSLLM.new_images_generation()`
- `DSSLLM.new_reranking()`
- `DSSLLMCompletionsQuery` and `DSSLLMCompletionQuery` convenience helpers when agent orchestration is specifically
  doing multi-output or reranking workflows.
- `agent_status`/`wake_up`/`shutdown`/`delete` are in this repo as optional actions with explicit dry-run; use only when
  project owner allows lifecycle changes.

## Actions and safety checks (this repo)

- Action: add/update/delete with `--apply` only after diff preview and safe test path.
- Action: include `project` explicitly on each command.
- Safety: keep tool and agent tests API-first (run, describe, query, status).
- Safety: prefer non-production or dedicated dev projects; include explicit allow flags for mutations/runs.

## Tutorial guidance (high-value only)

- Use `project.list_agents()` and `project.list_agent_tools()` first for discovery.
- For first-pass checks, prefer:
  - agent query smoke with short input prompt, then
  - raw settings diff and `patch()` flow for changes.
- For tool behavior validation, test `tool.run(...)` with context and memory fragments before editing tool code.
- Avoid heavy lifecycle actions in automation (`wake_up`, `shutdown`, `delete`) unless explicitly enabled.

## Notes from tutorials

- Start with existing official tutorials before adding custom flows:
  - Agents & tools conceptual page: https://developer.dataiku.com/latest/tutorials/genai/agents-and-tools/index.html
  - LLM Mesh API: https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html

## Test helpers used here

- Tool methods are tested in `tests/unit/test_services.py` with fake tool run, async helper calls, and run payload passthrough.
- Integration checks for create/get/patch/query/run remain in `tests/integration/test_live_dss_features.py`.

## Local summary

- Supported actions are discovery, settings patching, and query/run smoke paths for agents and tools.
- Mutations are dry-run by default and require explicit opt-in apply/allow flags for live runs.
- For safety, raw settings round-trip (`get_raw` → patch → `save`) is the canonical mutation pattern.

## Offline execution mode

- Use this file to decide which agent/tool actions are safe by default and which are explicit lifecycle operations.
- Offline work can cover command selection, payload planning, expected response shape, and local fallback behavior in unit tests.
- Online calls are required for query/run verification and for refreshing API method contracts.

## Internet refresh policy

- When to fetch:
  - Agent/tool API signatures change, or tool result semantics differ across DSS versions.
- Why fetch:
  - Agents are API-rich and small contract changes can alter tool/LLM payload formats.
- How:
  - Refresh against `agents` and `llm-mesh` references, then update this file and agent/tool service docs.
  - Re-run targeted integration tests for `agent get/create/patch/query` and `tool get/create/patch/run`.
