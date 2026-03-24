"""Agent operations."""

from __future__ import annotations

from typing import Any, Mapping

from ..diffing import json_diff
from ..patching import deep_merge
from ..errors import ValidationError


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

    def get(self, agent_id: str) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        settings = agent.get_settings().get_raw()
        return {
            "project_key": self.project.project_key,
            "agent_id": agent_id,
            "settings": settings,
        }

    VALID_AGENT_TYPES = {"PYTHON_AGENT", "TOOLS_USING_AGENT", "STRUCTURED_AGENT"}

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
        }
        if agent_type not in self.VALID_AGENT_TYPES:
            raise ValidationError(
                f"Unsupported agent type '{agent_type}'. Expected one of: "
                f"{', '.join(sorted(self.VALID_AGENT_TYPES))}."
            )
        if agent_type == "TOOLS_USING_AGENT" and not plugin_agent_type:
            raise ValidationError(
                "plugin_agent_type is required when agent_type=TOOLS_USING_AGENT."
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
    ) -> dict[str, Any]:
        agent = self.project.get_agent(agent_id)
        llm = agent.as_llm()
        completion = llm.new_completion()
        if system_message:
            completion.with_message(system_message, role="system")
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
