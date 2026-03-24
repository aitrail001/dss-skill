# Agents And Tools

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/agents.html
  - https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html
  - https://doc.dataiku.com/dss/latest/generative-ai/agents/code-agents.html
  - https://developer.dataiku.com/latest/tutorials/genai/agents-and-tools/index.html

## Agent APIs to implement first

- `dataikuapi.dss.project.DSSProject.list_agents()`
- `dataikuapi.dss.project.DSSProject.get_agent(agent_id)`
- `dataikuapi.dss.project.DSSProject.create_agent(name, type, plugin_agent_type=None)`
- `agent.get_settings()`
- `settings.get_raw()`
- `settings.save()`
- `settings.get_version_ids()`
- `settings.get_version_settings(version_id)`
- `agent.as_llm()`
- `llm.new_completion()`
- `completion.with_message(message, role="user")`
- `completion.with_tool_calls([...])`
- `completion.with_memory_fragment(...)`
- `completion.with_tool_validation_requests(...)`
- `completion.with_tool_validation_response(...)`
- `completion.execute()`
- `project.list_llms(purpose=None)`
- `agent.shutdown(version_id=None, force=False)` (only when intentional)
- `agent.status(version_id=None)`
- `agent.wake_up(version_id=None)`
- `agent.delete()`

## Supported agent types in this repo

- `PYTHON_AGENT`
- `TOOLS_USING_AGENT`
- `STRUCTURED_AGENT`

## Tool methods used here

- `dataikuapi.dss.project.DSSProject.list_agent_tools(include_shared=False)`
- `dataikuapi.dss.project.DSSProject.get_agent_tool(tool_id)`
- `dataikuapi.dss.project.DSSProject.new_agent_tool(type, name=None, id=None)`
- `tool.get_descriptor()`
- `tool.get_settings()`
- `settings.get_raw()`
- `settings.save()`
- `tool.run(input, context=None, subtool_name=None, memory_fragment=None, tool_validation_requests=None, tool_validation_responses=None)`

## Skill commands this docs implies

- `agent list-llms [--purpose] [--only-agent-ids]`
- `agent list-versions --agent ...`
- `agent get-version-settings --agent ... [--version-id ...]`
- `agent set-version-llm --agent ... --llm-id ... [--version-id ...]`
- `agent add-tool-to-version --agent ... --tool-id ... [--version-id ...]`
- `agent query --tool-calls ...`

## Constraints

- Patch raw settings instead of rebuilding schemas by hand.
- For Code Agents, validate that the selected code environment is Python 3.10+.
- Prefer API smoke queries after edits.
