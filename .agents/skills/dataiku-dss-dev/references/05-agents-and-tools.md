# Agents And Tools

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/tutorials/genai/index.html#gsc.tab=0
  - https://developer.dataiku.com/latest/tutorials/genai/agents-and-tools/index.html#gsc.tab=0
  - https://developer.dataiku.com/latest/concepts-and-examples/agents.html
  - https://developer.dataiku.com/latest/api-reference/python/agents.html#gsc.tab=0
  - https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html#gsc.tab=0
  - https://doc.dataiku.com/dss/latest/generative-ai/index.html
  - https://doc.dataiku.com/dss/latest/generative-ai/agents/code-agents.html

## Agent APIs to implement first

- `dataikuapi.dss.project.DSSProject.list_agents()`
- `dataikuapi.dss.project.DSSProject.get_agent(agent_id)`
- `dataikuapi.dss.project.DSSProject.create_agent(name, type, plugin_agent_type=None)`
- `dataikuapi.dss.project.DSSProject.list_llms(purpose=None)`
- `dataikuapi.dss.project.DSSProject.get_llm(llm_id)`
- `agent.get_settings()`
- `settings.get_raw()`
- `settings.save()`
- `agent.as_llm()`
- `agent.status(version_id=None)`
- `agent.wake_up(version_id=None)`
- `agent.shutdown(version_id=None, force=False)`
- `settings.get_version_ids()`
- `settings.get_version_settings(version_id)`
- `version_settings.llm_id`
- `version_settings.tools`
- `version_settings.add_tool(tool)`
- `agent.delete()`

## LLM Mesh methods used by this repo flow

- `DSSLLM` from `dataikuapi.dss.llm.DSSLLM`
- `DSSLLM.new_completion()`
- `DSSLLM.new_completions()` for batched prompts
- `completion.with_message(message, role="user")`
- `completion.with_memory_fragment(memory_fragment)`
- `completion.with_tool_calls(tool_calls)`
- `completion.with_tool_validation_requests(requests)`
- `completion.with_tool_validation_response(request_id, validated, arguments=None)`
- `completion.execute()`
- `DSSLLM.new_embeddings()` (deferred by default)
- `DSSLLM.new_reranking()` (deferred by default)
- `DSSLLM.new_images_generation()` (deferred by default)

## Tool APIs to implement first

- `dataikuapi.dss.project.DSSProject.list_agent_tools(include_shared=False)`
- `dataikuapi.dss.project.DSSProject.get_agent_tool(tool_id)`
- `dataikuapi.dss.project.DSSProject.new_agent_tool(type, name=None, id=None)`
- `tool.get_descriptor()`
- `tool.get_settings()`
- `settings.get_raw()`
- `settings.save()`
- `tool.run(input, context=None, subtool_name=None, memory_fragment=None, tool_validation_requests=None, tool_validation_responses=None)`
- `tool.as_langchain_structured_tool(context=None)` (optional; validate by type)
- `tool.describe_tool_call(input, descriptor, context=None, subtool_name=None)` (optional; validate by type)
- `dataikuapi.dss.project.DSSProject.new_agent_tool(type, ...)` + `with_knowledge_bank(kb)` where supported then `create()`

## Supported agent types in this repo

- `PYTHON_AGENT`
- `TOOLS_USING_AGENT`
- `STRUCTURED_AGENT`
- `PLUGIN_AGENT` documented, enable only with explicit project validation
- `RULE_AGENT` appears in some deployments; validate method contract before enabling generic create support

## High-value workflow for the skill

- Discovery and safety:
  - list/get first, then `get_settings().get_raw()` and `deep_merge` diff planning
  - prefer API-first smoke operations over any UI behavior checks
- Mutations:
  - keep raw-settings round-trip (`get_raw` -> patch merge -> `save`) as the mutation pattern
  - apply mutations only with explicit `--apply`/allow flags
- Runtime validation:
  - agent smoke path: `dku-skill agent query ...` and assert response shape
  - tool smoke path: `dku-skill tool run ...`
  - lifecycle operations are explicit and optional

## Do not do this now

- Don’t invent undocumented settings keys for agent/tool payloads.
- Don’t create/update agent tools blindly; discover first and patch exact intent.
- Don’t assume every tool exposes `as_langchain_structured_tool()` or `describe_tool_call()`.
- Don’t use browser E2E as the default validation for agents/tools.
- Don’t use `agent.delete()` / `agent.shutdown()` unless explicitly authorized in task context.
- Don’t assume any optional completion helper (for example streaming helpers) is available on all client versions.

## Skill command mapping

- `dku-skill agent list`
- `dku-skill agent get --agent ...`
- `dku-skill agent create --project ... --type PYTHON_AGENT|TOOLS_USING_AGENT|STRUCTURED_AGENT ...`
- `dku-skill agent patch --project ... --agent ... --patch-file ...`
- `dku-skill agent query --project ... --agent ...`
- `dku-skill agent list-llms [--purpose ...] [--only-agent-ids]`
- `dku-skill agent list-versions --project ... --agent ...`
- `dku-skill agent get-version-settings --project ... --agent ... --version-id ...`
- `dku-skill agent set-version-llm --project ... --agent ... --version-id ... --llm-id ...`
- `dku-skill agent add-tool-to-version --project ... --agent ... --version-id ... --tool-id ...`
- `dku-skill agent status --project ... --agent ...`
- `dku-skill agent wake-up --project ... --agent ...`
- `dku-skill agent shutdown --project ... --agent ...`
- `dku-skill tool list --project ...`
- `dku-skill tool get --project ... --tool ...`
- `dku-skill tool create --project ... --tool-type ...`
- `dku-skill tool patch --project ... --tool ... --patch-file ...`
- `dku-skill tool run --project ... --tool ... --input ...`
- `dku-skill tool describe --project ... --tool ...`
- `dku-skill tool delete --project ... --tool ...`

## Notes from tutorials

- Prioritize official tutorials before custom behavior:
  - creating custom tools
  - adding tools to visual agents
  - building LLM-backed agent workflows
- Use webapp/agent smoke patterns from tutorials when available (typically `/query` routes).
- For first-pass validation, use short prompts and strict timeouts before broader runs.

## Local summary

- This repo’s safe baseline: discovery, settings patch, and query/run smoke for agents and tools.
- Non-read operations remain guarded by explicit dry-run and explicit apply flags.
- LLM Mesh direct methods are intentionally feature-flagged through query/test flows before being expanded into new commands.

## Offline execution mode

- Offline, you can still prepare:
  - read-only planning
  - payload patch structure
  - expected response fields for query/run smoke outputs
- Online validation is required for:
  - `query` and `run` behavior
  - lifecycle action support checks
  - version-specific method availability

## Internet refresh policy

- Refresh when:
  - any of the docs pages referenced here changes
  - integration tests fail with API mismatch
  - runtime adds new safe helper methods you plan to use
- Refresh by checking `agents`, `llm-mesh`, and genai tutorial docs and updating:
  - command guidance
  - safety policy
  - any new non-mutating smoke checks
