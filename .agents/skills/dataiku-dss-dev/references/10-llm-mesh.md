# LLM Mesh

- Target DSS version: 14
- Last verified: 2026-03-24
- Official source URLs:
  - https://developer.dataiku.com/latest/api-reference/python/llm-mesh.html#gsc.tab=0
  - https://developer.dataiku.com/latest/tutorials/genai/index.html#gsc.tab=0
  - https://developer.dataiku.com/latest/api-reference/python/projects.html
  - https://developer.dataiku.com/latest/api-reference/python/agents.html#gsc.tab=0
  - https://developer.dataiku.com/latest/tutorials/webapps/common/api-llm/index.html
  - https://doc.dataiku.com/dss/latest/generative-ai/index.html

## Why this is relevant to this skill

- Agents and webapps can expose LLM-backed behavior through project-level model resources and runtime `/query` endpoints.
- For this repo, LLM Mesh should be used as an execution/smoke layer first, not as raw model wiring by default.

## Core APIs to align with

- `DSSProject.list_llms(...)`
- `DSSProject.get_llm(llm_id)`
- `DSSProject.new_agent_tool(...)` and tool-based flow integration
- `DSSAgent.as_llm()`
- `DSSLLM.new_completion()`
- `DSSLLM.new_completions()` for multi-completion paths
- `DSSLLM.new_embeddings()` (defer by default)
- `DSSLLM.new_reranking()` (defer)
- `DSSLLM.new_images_generation()` (defer)
- Completion/query builder methods seen in docs:
  - `DSSLLMCompletionQuery.with_message`
  - `DSSLLMCompletionQuery.with_memory_fragment`
  - `DSSLLMCompletionQuery.with_tool_calls`
  - `DSSLLMCompletionQuery.with_tool_validation_requests`
  - `DSSLLMCompletionQuery.with_tool_validation_response`
  - `DSSLLMCompletionsQuerySingleQuery`
  - `DSSLLMCompletionQueryMultipartToolOutput`
  - `DSSLLMCompletionResponse`
  - `DSSLLMCompletionsResponse`
- `DSSLLMCompletionsQuery.execute()`
- `DSSLLMCompletionQuery.execute_streamed()` when streaming clients are enabled
- `DSSLLMCompletionQuery.execute()`

## Actions the skill can safely support now

- `agent query` smoke checks (safe path) using agent-backed LLM execution.
- `agent query` response-shape checks:
  - confirm `success`, `text`, and `tool_calls`/`tool_validation_requests` when contract exposes them
  - report any validation/request failures with input/output snapshots
- Preserve a conservative read-before-write flow:
  - read existing settings
- patch raw settings
  - save only with explicit apply

## Actions to defer for explicit design

- Direct service-level commands for raw `DSSLLM` creation/execution outside existing agent runtime.
- Multi-modal/image endpoints and reranking workflows unless a real use-case demands them.
- Custom `as_json_schema`/`execute_streamed` contracts without client verification per instance.

## Tutorial-driven checks

- Prefer headless route checks first:
  - create minimal backend `/query` payload and verify via authenticated API route
  - only add browser-level app checks after API responses are stable
- For LLM agentic webapps, keep smoke payloads small and deterministic:
  - short prompts, short timeouts, explicit expected schema when possible

## Safety checks

- Do not run model-level writes that alter prompts or tool graphs without:
  - explicit target project
  - object diff
  - `--apply` confirmation path
- Keep API key usage external to committed files (`config/dss.toml` only).
- Default to non-destructive validation on dedicated test projects.

## Skill updates implied

- Add this tile to staged rollout after `05-agents-and-tools.md` and before scenario/e2e sequencing.
- Document when to trigger internet refresh:
  - when LLM Mesh signatures change in Dataiku release notes
  - when integration tests indicate missing/renamed methods

## Local summary

- LLM Mesh is treated as execution-and-smoke first: use agent-backed query/response paths before direct model/tool mutations.
- Runtime write paths remain behind explicit apply flags and read-before-write diff review.
- Direct raw query APIs are documented but intentionally gated until validation confirms their stability in this installation.

## Offline execution mode

- Use this file to prepare safe query payloads and expected response fields (`success`, `text`, and optional tool traces).
- Offline work can still define retry budgets, payload guards, and runbook commands for API smoke checks.
- No live API calls are performed in offline mode.

## Internet refresh policy

- Refresh references when DSS/API signatures drift or runtime behavior changes (`DSSLLM*`, agent query responses, tool-call fields).
- Prefer refresh before enabling deferred API surfaces (`new_embeddings`, `new_reranking`, `new_images_generation`, streamed execution) as defaults.
- After refresh, run targeted unit + integration smoke checks before switching from dry-run to applied changes.
