"""Agent tool operations."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from ..diffing import json_diff
from ..patching import deep_merge
from ..errors import ValidationError


class ToolsService:
    """List, create, patch, and run DSS agent tools."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self, *, include_shared: bool = False) -> dict[str, Any]:
        tools = self.project.list_agent_tools(include_shared=include_shared)
        return {
            "project_key": self.project.project_key,
            "tools": [
                {
                    "id": item.id,
                    "name": item.name,
                    "type": item.type,
                }
                for item in tools
            ],
        }

    def get(self, tool_id: str) -> dict[str, Any]:
        tool = self.project.get_agent_tool(tool_id)
        settings = tool.get_settings().get_raw()
        descriptor = tool.get_descriptor()
        return {
            "project_key": self.project.project_key,
            "tool_id": tool_id,
            "settings": settings,
            "descriptor": descriptor,
        }

    def create(
        self,
        *,
        tool_type: str,
        name: str | None = None,
        tool_id: str | None = None,
        knowledge_bank: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "tool_type": tool_type,
            "name": name,
            "tool_id": tool_id,
            "knowledge_bank": knowledge_bank,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result

        creator = self.project.new_agent_tool(tool_type, name=name, id=tool_id)
        if knowledge_bank:
            if not hasattr(creator, "with_knowledge_bank"):
                raise ValidationError(
                    "knowledge_bank is only supported for tool creators exposing with_knowledge_bank()."
                )
            creator.with_knowledge_bank(knowledge_bank)
        tool = creator.create()
        return {**result, "applied": True, "tool_id": tool.id}

    def patch(
        self,
        tool_id: str,
        patch_data: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        tool = self.project.get_agent_tool(tool_id)
        settings = tool.get_settings()
        before = settings.get_raw()
        after = deep_merge(before, dict(patch_data))
        diff = json_diff(before, after, fromfile=f"{tool_id}:remote", tofile=f"{tool_id}:local")
        changed = before != after
        result = {
            "project_key": self.project.project_key,
            "tool_id": tool_id,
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

    def run(
        self,
        tool_id: str,
        *,
        input_text: str,
        context: dict[str, Any] | None = None,
        subtool_name: str | None = None,
        memory_fragment: dict[str, Any] | None = None,
        tool_validation_requests: Sequence[dict[str, Any]] | None = None,
        tool_validation_responses: Sequence[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        tool = self.project.get_agent_tool(tool_id)
        result = tool.run(
            input_text,
            context=context,
            subtool_name=subtool_name,
            memory_fragment=memory_fragment,
            tool_validation_requests=tool_validation_requests,
            tool_validation_responses=tool_validation_responses,
        )
        return {
            "project_key": self.project.project_key,
            "tool_id": tool_id,
            "result": result,
        }

    def delete(self, tool_id: str, *, dry_run: bool = True) -> dict[str, Any]:
        tool = self.project.get_agent_tool(tool_id)
        if not hasattr(tool, "delete"):
            raise ValidationError(
                f"The tool '{tool_id}' does not expose delete()."
            )
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "tool_id": tool_id,
                "changed": True,
                "dry_run": True,
                "would_remove": True,
            }
        tool.delete()
        return {
            "project_key": self.project.project_key,
            "tool_id": tool_id,
            "changed": True,
            "dry_run": False,
            "applied": True,
        }

    def as_langchain_structured_tool(
        self,
        tool_id: str,
        *,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tool = self.project.get_agent_tool(tool_id)
        adapter = getattr(tool, "as_langchain_structured_tool", None)
        if not callable(adapter):
            raise ValidationError(
                f"Tool '{tool_id}' does not support as_langchain_structured_tool()."
            )
        structured_tool = adapter(context=context)
        return {
            "project_key": self.project.project_key,
            "tool_id": tool_id,
            "structured_tool": structured_tool,
        }

    def describe_tool_call(
        self,
        tool_id: str,
        input_text: str,
        descriptor: dict[str, Any],
        *,
        context: dict[str, Any] | None = None,
        subtool_name: str | None = None,
    ) -> dict[str, Any]:
        tool = self.project.get_agent_tool(tool_id)
        describer = getattr(tool, "describe_tool_call", None)
        if not callable(describer):
            raise ValidationError(f"Tool '{tool_id}' does not support describe_tool_call().")
        description = describer(
            input_text,
            descriptor,
            context=context,
            subtool_name=subtool_name,
        )
        return {
            "project_key": self.project.project_key,
            "tool_id": tool_id,
            "description": description,
        }
