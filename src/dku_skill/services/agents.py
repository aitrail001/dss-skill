"""Agent operations."""

from __future__ import annotations

from typing import Any, Mapping

from ..diffing import json_diff
from ..patching import deep_merge
from ..errors import ValidationError


def _agent_tool_id(item: object) -> str | None:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        raw_tool = item.get("toolRef", item.get("tool_id", item.get("id")))
        if isinstance(raw_tool, str):
            return raw_tool
        return None

    tool_ref = getattr(item, "toolRef", None) or getattr(item, "tool_ref", None)
    if isinstance(tool_ref, str):
        return tool_ref
    if isinstance(tool_ref, dict):
        if isinstance(tool_ref.get("toolRef"), str):
            return str(tool_ref.get("toolRef"))
        if isinstance(tool_ref.get("id"), str):
            return str(tool_ref.get("id"))
    tool_id = getattr(item, "id", None)
    if isinstance(tool_id, str):
        return tool_id
    return None


def _agent_attr(item: object, name: str) -> Any:
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)


class AgentsService:
    """List, create, patch, and query DSS agents."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self) -> dict[str, Any]:
        agents = self.project.list_agents()
        return {
            "project_key": self.project.project_key,
            "agents": [
                {
                    "id": getattr(item, "id", None),
                    "name": getattr(item, "name", None),
                    "project_key": getattr(item, "project_key", self.project.project_key),
                }
                for item in agents
            ],
        }

    def list_llms(self, purpose: str | None = None, *, only_agent_ids: bool = False) -> dict[str, Any]:
        if not hasattr(self.project, "list_llms"):
            raise ValidationError("The connected DSS client does not expose list_llms().")
        if purpose is None:
            llms = self.project.list_llms()
        else:
            llms = self.project.list_llms(purpose=purpose)

        normalized = []
        for item in llms:
            llm_id = _agent_attr(item, "id")
            if only_agent_ids and isinstance(llm_id, str) and "agent:" not in llm_id:
                continue
            normalized.append(
                {
                    "id": llm_id,
                    "type": _agent_attr(item, "type"),
                    "description": _agent_attr(item, "description"),
                }
            )

        return {
            "project_key": self.project.project_key,
            "purpose": purpose,
            "only_agent_ids": only_agent_ids,
            "llms": normalized,
        }

    def _get_agent_and_settings(self, agent_id: str) -> tuple[Any, Any]:
        agent = self.project.get_agent(agent_id)
        settings = agent.get_settings()
        if not hasattr(settings, "get_raw"):
            raise ValidationError(
                "Agent settings object from the connected DSS client is unsupported for get raw settings operations."
            )
        return agent, settings

    def list_versions(self, agent_id: str) -> dict[str, Any]:
        _, settings = self._get_agent_and_settings(agent_id)
        if not hasattr(settings, "get_version_ids"):
            raise ValidationError(
                "The connected DSS client does not expose agent settings version helpers."
            )
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "active_version": getattr(settings, "active_version", None),
            "version_ids": settings.get_version_ids(),
        }

    def get_version_settings(self, agent_id: str, version_id: str | None = None) -> dict[str, Any]:
        _, settings = self._get_agent_and_settings(agent_id)
        if not hasattr(settings, "get_version_settings"):
            raise ValidationError(
                "The connected DSS client does not expose version settings methods for agents."
            )

        selected_version = version_id or getattr(settings, "active_version", None)
        if selected_version is None:
            raise ValidationError("No active agent version found. Specify --version-id explicitly.")
        version_settings = settings.get_version_settings(selected_version)

        raw_tools = getattr(version_settings, "tools", [])
        tools = [_agent_tool_id(item) for item in raw_tools if _agent_tool_id(item)]
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "version_id": selected_version,
            "llm_id": getattr(version_settings, "llm_id", None),
            "tools": tools,
            "raw_tools": raw_tools,
        }

    def set_version_llm(
        self,
        agent_id: str,
        llm_id: str,
        version_id: str | None = None,
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        _, settings = self._get_agent_and_settings(agent_id)
        if not hasattr(settings, "get_version_settings"):
            raise ValidationError("The connected DSS client does not expose get_version_settings().")
        if not hasattr(settings, "save"):
            raise ValidationError("The connected DSS client does not expose settings.save().")

        selected_version = version_id or getattr(settings, "active_version", None)
        if selected_version is None:
            raise ValidationError("No active agent version found. Specify --version-id explicitly.")
        version_settings = settings.get_version_settings(selected_version)
        current_llm = getattr(version_settings, "llm_id", None)
        changed = current_llm != llm_id
        result = {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "version_id": selected_version,
            "dry_run": dry_run,
            "changed": changed,
            "before_llm_id": current_llm,
            "after_llm_id": llm_id,
        }
        if dry_run or not changed:
            return result

        version_settings.llm_id = llm_id
        settings.save()
        result["applied"] = True
        return result

    def add_tool_to_version(
        self,
        agent_id: str,
        tool_id: str,
        version_id: str | None = None,
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        _, settings = self._get_agent_and_settings(agent_id)
        if not hasattr(settings, "get_version_settings"):
            raise ValidationError("The connected DSS client does not expose get_version_settings().")
        if not hasattr(settings, "save"):
            raise ValidationError("The connected DSS client does not expose settings.save().")

        selected_version = version_id or getattr(settings, "active_version", None)
        if selected_version is None:
            raise ValidationError("No active agent version found. Specify --version-id explicitly.")
        version_settings = settings.get_version_settings(selected_version)
        if not hasattr(version_settings, "add_tool"):
            raise ValidationError("The connected DSS client does not expose add_tool() on version settings.")

        current_tools = [
            _agent_tool_id(item)
            for item in getattr(version_settings, "tools", [])
            if _agent_tool_id(item) is not None
        ]
        changed = tool_id not in current_tools
        result = {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "version_id": selected_version,
            "tool_id": tool_id,
            "dry_run": dry_run,
            "changed": changed,
        }
        if dry_run or not changed:
            return result

        tool = self.project.get_agent_tool(tool_id)
        version_settings.add_tool(tool)
        settings.save()
        result["applied"] = True
        return result

    def get(self, agent_id: str) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        settings = agent.get_settings().get_raw()
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "settings": settings,
        }

    VALID_AGENT_TYPES = {"PYTHON_AGENT", "TOOLS_USING_AGENT", "STRUCTURED_AGENT", "PLUGIN_AGENT"}

    def create(
        self,
        *,
        name: str,
        agent_type: str,
        plugin_agent_type: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "name": name,
            "agent_type": agent_type,
            "plugin_agent_type": plugin_agent_type,
            "dry_run": dry_run,
            "changed": True,
        }
        if agent_type not in self.VALID_AGENT_TYPES:
            raise ValidationError(
                f"Unsupported agent type '{agent_type}'. Expected one of: "
                f"{', '.join(sorted(self.VALID_AGENT_TYPES))}."
            )
        if agent_type in {"TOOLS_USING_AGENT", "PLUGIN_AGENT"} and not plugin_agent_type:
            raise ValidationError(
                f"plugin_agent_type is required when agent_type={agent_type}."
            )
        if dry_run:
            return result

        agent = self.project.create_agent(name, agent_type, plugin_agent_type=plugin_agent_type)
        return {**result, "applied": True, "agent_id": agent.id}

    def patch(
        self,
        agent_id: str,
        patch_data: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        settings = agent.get_settings()
        before = settings.get_raw()
        after = deep_merge(before, dict(patch_data))
        diff = json_diff(before, after, fromfile=f"{agent_id}:remote", tofile=f"{agent_id}:local")
        changed = before != after
        result = {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        raw = settings.get_raw()
        raw.clear()
        raw.update(after)
        settings.save()
        result["applied"] = True
        return result

    def query(
        self,
        agent_id: str,
        *,
        message: str,
        system_message: str | None = None,
        memory_fragment: dict[str, Any] | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
        tool_validation_requests: list[dict[str, Any]] | None = None,
        tool_validation_responses: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        llm = agent.as_llm()
        completion = llm.new_completion()
        if system_message:
            completion.with_message(system_message, role="system")
        if tool_calls is not None:
            completion.with_tool_calls(tool_calls)
        if memory_fragment is not None:
            completion.with_memory_fragment(memory_fragment)
        if tool_validation_requests is not None:
            completion.with_tool_validation_requests(tool_validation_requests)
        if tool_validation_responses is not None:
            if not isinstance(tool_validation_responses, list):
                raise ValidationError(
                    "tool_validation_responses must be a list of validation response dicts."
                )
            for item in tool_validation_responses:
                request_id = item.get("validation_request_id") if isinstance(item, dict) else None
                validated = item.get("validated") if isinstance(item, dict) else None
                arguments = item.get("arguments") if isinstance(item, dict) else None
                if request_id is None or validated is None:
                    raise ValidationError(
                        "Each tool_validation_response must include validation_request_id and validated."
                    )
                completion.with_tool_validation_response(
                    request_id,
                    validated,
                    arguments=arguments,
                )
        completion.with_message(message, role="user")
        response = completion.execute()
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "success": response.success,
            "text": response.text,
            "tool_calls": response.tool_calls,
            "tool_validation_requests": response.tool_validation_requests,
            "memory_fragment": response.memory_fragment,
        }

    def status(self, agent_id: str, version_id: str | None = None) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        if not hasattr(agent, "status"):
            raise ValidationError(
                "The connected DSS client does not expose agent.status() for this project/client version."
            )
        if version_id is None:
            response = agent.status()
        else:
            response = agent.status(version_id=version_id)
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "version_id": version_id,
            "status": response,
        }

    def wake_up(
        self,
        agent_id: str,
        version_id: str | None = None,
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        if not hasattr(agent, "wake_up"):
            raise ValidationError(
                "The connected DSS client does not expose agent.wake_up() for this project/client version."
            )
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "agent_id": agent_id,
                "version_id": version_id,
                "changed": True,
                "dry_run": True,
                "next_step": "Re-run with --apply to wake this agent.",
            }
        if version_id is None:
            result = agent.wake_up()
        else:
            result = agent.wake_up(version_id=version_id)
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "version_id": version_id,
            "dry_run": False,
            "changed": True,
            "applied": True,
            "result": result,
        }

    def shutdown(
        self,
        agent_id: str,
        version_id: str | None = None,
        *,
        force: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        if not hasattr(agent, "shutdown"):
            raise ValidationError(
                "The connected DSS client does not expose agent.shutdown() for this project/client version."
            )
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "agent_id": agent_id,
                "version_id": version_id,
                "force": force,
                "changed": True,
                "dry_run": True,
                "next_step": "Re-run with --apply to shut down this agent.",
            }
        if version_id is None:
            result = agent.shutdown(force=force)
        else:
            result = agent.shutdown(version_id=version_id, force=force)
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "version_id": version_id,
            "force": force,
            "dry_run": False,
            "changed": True,
            "applied": True,
            "result": result,
        }

    def delete(self, agent_id: str, *, dry_run: bool = True) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        if not hasattr(agent, "delete"):
            raise ValidationError(
                "The connected DSS client does not expose agent.delete() for this project/client version."
            )
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "agent_id": agent_id,
                "changed": True,
                "dry_run": True,
                "next_step": "Re-run with --apply to remove this agent.",
            }
        agent.delete()
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "changed": True,
            "dry_run": False,
            "applied": True,
        }
