"""CLI entrypoint for DSS operations."""

from __future__ import annotations

import argparse
from dataclasses import asdict, is_dataclass
import json
from pathlib import Path
import sys
from typing import Any, Callable

from .client import get_client
from .config import load_config
from .errors import ConfigError, DKUSkillError, ValidationError
from .services import (
    AgentsService,
    LibrariesService,
    RecipesService,
    ScenariosService,
    ToolsService,
    WebappsService,
)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "handler"):
        parser.print_help()
        return 1

    try:
        result = args.handler(args)
    except (ConfigError, ValidationError, DKUSkillError, FileNotFoundError) as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 2
    except Exception as exc:  # pragma: no cover
        _print_json({"ok": False, "error": str(exc), "type": exc.__class__.__name__})
        return 3

    _print_json({"ok": True, "result": result})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dku-skill")
    parser.add_argument("--config", default="config/dss.toml", help="Path to DSS config TOML.")
    subparsers = parser.add_subparsers(dest="command")

    ping_parser = subparsers.add_parser("ping", help="Check DSS connectivity.")
    ping_parser.set_defaults(handler=_handle_ping)

    projects_parser = subparsers.add_parser("projects", help="Project discovery.")
    projects_sub = projects_parser.add_subparsers(dest="projects_command")
    projects_list = projects_sub.add_parser("list", help="List accessible projects.")
    projects_list.set_defaults(handler=_handle_projects_list)

    library_parser = subparsers.add_parser("library", help="Project library operations.")
    library_sub = library_parser.add_subparsers(dest="library_command")
    library_list = library_sub.add_parser("list", help="List library path contents.")
    _add_project_arg(library_list)
    library_list.add_argument("--path", default="/")
    library_list.set_defaults(handler=_handle_library_list)

    library_read = library_sub.add_parser("read", help="Read a library file.")
    _add_project_arg(library_read)
    library_read.add_argument("--path", required=True)
    library_read.set_defaults(handler=_handle_library_read)

    library_write = library_sub.add_parser("write", help="Write a library file.")
    _add_project_arg(library_write)
    library_write.add_argument("--path", required=True)
    _add_content_args(library_write)
    _add_apply_flag(library_write)
    library_write.set_defaults(handler=_handle_library_write)

    recipe_parser = subparsers.add_parser("recipe", help="Recipe operations.")
    recipe_sub = recipe_parser.add_subparsers(dest="recipe_command")
    recipe_list = recipe_sub.add_parser("list", help="List recipes.")
    _add_project_arg(recipe_list)
    recipe_list.set_defaults(handler=_handle_recipe_list)

    recipe_create = recipe_sub.add_parser("create-python", help="Create a Python recipe.")
    _add_project_arg(recipe_create)
    recipe_create.add_argument("--name", required=True)
    recipe_create.add_argument("--input", action="append", dest="inputs", default=[])
    recipe_create.add_argument("--output-dataset", required=True)
    recipe_create.add_argument("--connection", required=True)
    recipe_create.add_argument("--overwrite-existing", action="store_true")
    recipe_create.add_argument("--overwrite-output", action="store_true")
    _add_content_args(recipe_create, content_name="script")
    _add_apply_flag(recipe_create)
    recipe_create.set_defaults(handler=_handle_recipe_create)

    recipe_read = recipe_sub.add_parser("read", help="Read recipe payload.")
    _add_project_arg(recipe_read)
    recipe_read.add_argument("--recipe", required=True)
    recipe_read.set_defaults(handler=_handle_recipe_read)

    recipe_write = recipe_sub.add_parser("write", help="Update recipe payload.")
    _add_project_arg(recipe_write)
    recipe_write.add_argument("--recipe", required=True)
    _add_content_args(recipe_write, content_name="payload")
    _add_apply_flag(recipe_write)
    recipe_write.set_defaults(handler=_handle_recipe_write)

    recipe_status = recipe_sub.add_parser("status", help="Get recipe status.")
    _add_project_arg(recipe_status)
    recipe_status.add_argument("--recipe", required=True)
    recipe_status.set_defaults(handler=_handle_recipe_status)

    recipe_run = recipe_sub.add_parser("run", help="Run a recipe.")
    _add_project_arg(recipe_run)
    recipe_run.add_argument("--recipe", required=True)
    recipe_run.add_argument("--no-fail", action="store_true")
    recipe_run.add_argument("--no-wait", action="store_true")
    recipe_run.set_defaults(handler=_handle_recipe_run)

    scenario_parser = subparsers.add_parser("scenario", help="Scenario operations.")
    scenario_sub = scenario_parser.add_subparsers(dest="scenario_command")
    scenario_run = scenario_sub.add_parser("run-and-wait", help="Run a scenario and wait.")
    _add_project_arg(scenario_run)
    scenario_run.add_argument("--scenario")
    _add_json_input_args(scenario_run, "params")
    scenario_run.add_argument("--no-fail", action="store_true")
    scenario_run.set_defaults(handler=_handle_scenario_run_and_wait)

    webapp_parser = subparsers.add_parser("webapp", help="Webapp operations.")
    webapp_sub = webapp_parser.add_subparsers(dest="webapp_command")
    webapp_list = webapp_sub.add_parser("list", help="List webapps.")
    _add_project_arg(webapp_list)
    webapp_list.add_argument(
        "--as-type",
        choices=["listitems", "objects"],
        default="listitems",
        help="Return webapps as list items (default) or objects.",
    )
    webapp_list.set_defaults(handler=_handle_webapp_list)

    webapp_create = webapp_sub.add_parser("create", help="Create a webapp.")
    _add_project_arg(webapp_create)
    webapp_create.add_argument("--name", required=True)
    webapp_create.add_argument("--type", default="STREAMLIT", help="Webapp type value, e.g. STREAMLIT.")
    webapp_create.add_argument("--from-webapp")
    _add_json_input_args(webapp_create, "settings", required=False)
    _add_apply_flag(webapp_create)
    webapp_create.set_defaults(handler=_handle_webapp_create)

    webapp_get = webapp_sub.add_parser("get", help="Get webapp settings.")
    _add_project_arg(webapp_get)
    webapp_get.add_argument("--webapp", required=True)
    webapp_get.set_defaults(handler=_handle_webapp_get)

    webapp_patch = webapp_sub.add_parser("patch", help="Patch webapp settings.")
    _add_project_arg(webapp_patch)
    webapp_patch.add_argument("--webapp", required=True)
    _add_json_input_args(webapp_patch, "patch")
    _add_apply_flag(webapp_patch)
    webapp_patch.set_defaults(handler=_handle_webapp_patch)

    webapp_restart = webapp_sub.add_parser("restart", help="Restart a webapp backend.")
    _add_project_arg(webapp_restart)
    webapp_restart.add_argument("--webapp", required=True)
    webapp_restart.add_argument("--no-wait", action="store_true")
    _add_apply_flag(webapp_restart)
    webapp_restart.set_defaults(handler=_handle_webapp_restart)

    webapp_stop = webapp_sub.add_parser("stop", help="Stop a webapp backend.")
    _add_project_arg(webapp_stop)
    webapp_stop.add_argument("--webapp", required=True)
    webapp_stop.add_argument("--no-wait", action="store_true")
    _add_apply_flag(webapp_stop)
    webapp_stop.set_defaults(handler=_handle_webapp_stop)

    webapp_state = webapp_sub.add_parser("state", help="Get current webapp state.")
    _add_project_arg(webapp_state)
    webapp_state.add_argument("--webapp", required=True)
    webapp_state.set_defaults(handler=_handle_webapp_state)

    webapp_backend = webapp_sub.add_parser("backend", help="Get webapp backend client details.")
    _add_project_arg(webapp_backend)
    webapp_backend.add_argument("--webapp", required=True)
    webapp_backend.set_defaults(handler=_handle_webapp_backend)

    webapp_smoke = webapp_sub.add_parser("smoke", help="Smoke-test a webapp backend path.")
    _add_project_arg(webapp_smoke)
    webapp_smoke.add_argument("--webapp", required=True)
    webapp_smoke.add_argument("--path")
    webapp_smoke.add_argument("--timeout", type=int)
    webapp_smoke.set_defaults(handler=_handle_webapp_smoke)

    agent_parser = subparsers.add_parser("agent", help="Agent operations.")
    agent_sub = agent_parser.add_subparsers(dest="agent_command")
    agent_list = agent_sub.add_parser("list", help="List agents.")
    _add_project_arg(agent_list)
    agent_list.set_defaults(handler=_handle_agent_list)

    agent_create = agent_sub.add_parser("create", help="Create an agent.")
    _add_project_arg(agent_create)
    agent_create.add_argument("--name", required=True)
    agent_create.add_argument(
        "--type",
        required=True,
        choices=["PYTHON_AGENT", "TOOLS_USING_AGENT", "STRUCTURED_AGENT"],
    )
    agent_create.add_argument("--plugin-agent-type")
    _add_apply_flag(agent_create)
    agent_create.set_defaults(handler=_handle_agent_create)

    agent_get = agent_sub.add_parser("get", help="Get agent settings.")
    _add_project_arg(agent_get)
    agent_get.add_argument("--agent", required=True)
    agent_get.set_defaults(handler=_handle_agent_get)

    agent_patch = agent_sub.add_parser("patch", help="Patch agent settings.")
    _add_project_arg(agent_patch)
    agent_patch.add_argument("--agent", required=True)
    _add_json_input_args(agent_patch, "patch")
    _add_apply_flag(agent_patch)
    agent_patch.set_defaults(handler=_handle_agent_patch)

    agent_query = agent_sub.add_parser("query", help="Query an agent through as_llm().")
    _add_project_arg(agent_query)
    agent_query.add_argument("--agent", required=True)
    agent_query.add_argument("--message", required=True)
    agent_query.add_argument("--system-message")
    agent_query.set_defaults(handler=_handle_agent_query)

    tool_parser = subparsers.add_parser("tool", help="Agent tool operations.")
    tool_sub = tool_parser.add_subparsers(dest="tool_command")
    tool_list = tool_sub.add_parser("list", help="List tools.")
    _add_project_arg(tool_list)
    tool_list.add_argument("--include-shared", action="store_true")
    tool_list.set_defaults(handler=_handle_tool_list)

    tool_create = tool_sub.add_parser("create", help="Create a tool.")
    _add_project_arg(tool_create)
    tool_create.add_argument("--type", required=True)
    tool_create.add_argument("--name")
    tool_create.add_argument("--tool-id")
    tool_create.add_argument("--knowledge-bank")
    _add_apply_flag(tool_create)
    tool_create.set_defaults(handler=_handle_tool_create)

    tool_get = tool_sub.add_parser("get", help="Get tool settings.")
    _add_project_arg(tool_get)
    tool_get.add_argument("--tool", required=True)
    tool_get.set_defaults(handler=_handle_tool_get)

    tool_patch = tool_sub.add_parser("patch", help="Patch tool settings.")
    _add_project_arg(tool_patch)
    tool_patch.add_argument("--tool", required=True)
    _add_json_input_args(tool_patch, "patch")
    _add_apply_flag(tool_patch)
    tool_patch.set_defaults(handler=_handle_tool_patch)

    tool_run = tool_sub.add_parser("run", help="Run a tool.")
    _add_project_arg(tool_run)
    tool_run.add_argument("--tool", required=True)
    tool_run.add_argument("--input", required=True)
    tool_run.add_argument("--subtool-name")
    _add_json_input_args(tool_run, "context", required=False)
    tool_run.set_defaults(handler=_handle_tool_run)

    return parser


def _handle_ping(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    client = get_client(config)
    project_keys = client.list_project_keys()
    return {
        "host": config.dss.host,
        "project_count": len(project_keys),
        "project_keys": project_keys,
        "source_path": str(config.source_path) if config.source_path else None,
        "used_home_fallback": config.used_home_fallback,
    }


def _handle_projects_list(args: argparse.Namespace) -> dict[str, Any]:
    client = _load_client(args)
    return {"projects": client.list_projects()}


def _handle_library_list(args: argparse.Namespace) -> dict[str, Any]:
    service = LibrariesService(_load_project(args))
    return service.list(path=args.path)


def _handle_library_read(args: argparse.Namespace) -> dict[str, Any]:
    service = LibrariesService(_load_project(args))
    return service.read(args.path)


def _handle_library_write(args: argparse.Namespace) -> dict[str, Any]:
    service = LibrariesService(_load_project(args))
    content = _resolve_text_input(args, "content")
    return service.write(args.path, content, dry_run=not args.apply)


def _handle_recipe_list(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.list()


def _handle_recipe_create(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    script = _resolve_text_input(args, "script")
    return service.create_python(
        name=args.name,
        inputs=args.inputs,
        output_dataset=args.output_dataset,
        connection=args.connection,
        script=script,
        dry_run=not args.apply,
        overwrite_output=args.overwrite_output,
        overwrite_existing=args.overwrite_existing,
    )


def _handle_recipe_read(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.read(args.recipe)


def _handle_recipe_write(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    payload = _resolve_text_input(args, "payload")
    return service.write(args.recipe, payload, dry_run=not args.apply)


def _handle_recipe_status(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.status(args.recipe)


def _handle_recipe_run(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.run(args.recipe, wait=not args.no_wait, no_fail=args.no_fail)


def _handle_scenario_run_and_wait(args: argparse.Namespace) -> dict[str, Any]:
    project = _load_project(args)
    config = load_config(args.config)
    scenario_id = args.scenario or config.defaults.scenario_id
    if not scenario_id:
        raise ConfigError(
            "A scenario id is required. Pass --scenario or set defaults.scenario_id."
        )
    service = ScenariosService(project)
    params = _resolve_json_input(args, "params")
    return service.run_and_wait(scenario_id, params=params, no_fail=args.no_fail)


def _handle_webapp_list(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    return service.list(as_type=args.as_type)


def _handle_webapp_get(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    return service.get(args.webapp)


def _handle_webapp_create(args: argparse.Namespace) -> dict[str, Any]:
    project = _load_project(args)
    service = WebappsService(project)
    settings = _resolve_json_input(args, "settings")
    if settings is None and args.from_webapp:
        settings = service.get(args.from_webapp)["settings"]
    return service.create(
        name=args.name,
        webapp_type=args.type,
        initial_settings=settings,
        dry_run=not args.apply,
    )


def _handle_webapp_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    patch_data = _resolve_json_input(args, "patch")
    return service.patch(args.webapp, patch_data, dry_run=not args.apply)


def _handle_webapp_restart(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    return service.restart(args.webapp, wait=not args.no_wait, dry_run=not args.apply)


def _handle_webapp_stop(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    return service.stop(args.webapp, wait=not args.no_wait, dry_run=not args.apply)


def _handle_webapp_state(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    return service.get_state(args.webapp)


def _handle_webapp_backend(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    return service.get_backend_client(args.webapp)


def _handle_webapp_smoke(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    service = WebappsService(_load_project(args))
    path = args.path or config.defaults.webapp_smoke_path
    timeout = args.timeout or config.defaults.webapp_smoke_timeout_seconds
    return service.smoke(args.webapp, path=path, timeout_seconds=timeout)


def _handle_agent_list(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.list()


def _handle_agent_create(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.create(
        name=args.name,
        agent_type=args.type,
        plugin_agent_type=args.plugin_agent_type,
        dry_run=not args.apply,
    )


def _handle_agent_get(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.get(args.agent)


def _handle_agent_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    patch_data = _resolve_json_input(args, "patch")
    return service.patch(args.agent, patch_data, dry_run=not args.apply)


def _handle_agent_query(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.query(args.agent, message=args.message, system_message=args.system_message)


def _handle_tool_list(args: argparse.Namespace) -> dict[str, Any]:
    service = ToolsService(_load_project(args))
    return service.list(include_shared=args.include_shared)


def _handle_tool_create(args: argparse.Namespace) -> dict[str, Any]:
    service = ToolsService(_load_project(args))
    return service.create(
        tool_type=args.type,
        name=args.name,
        tool_id=args.tool_id,
        knowledge_bank=args.knowledge_bank,
        dry_run=not args.apply,
    )


def _handle_tool_get(args: argparse.Namespace) -> dict[str, Any]:
    service = ToolsService(_load_project(args))
    return service.get(args.tool)


def _handle_tool_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = ToolsService(_load_project(args))
    patch_data = _resolve_json_input(args, "patch")
    return service.patch(args.tool, patch_data, dry_run=not args.apply)


def _handle_tool_run(args: argparse.Namespace) -> dict[str, Any]:
    service = ToolsService(_load_project(args))
    context = _resolve_json_input(args, "context")
    return service.run(args.tool, input_text=args.input, context=context, subtool_name=args.subtool_name)


def _load_client(args: argparse.Namespace) -> Any:
    config = load_config(args.config)
    return get_client(config)


def _load_project(args: argparse.Namespace) -> Any:
    config = load_config(args.config)
    client = get_client(config)
    project_key = config.require_project_key(getattr(args, "project", None))
    return client.get_project(project_key)


def _add_project_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project", help="Explicit DSS project key.")


def _add_apply_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply the remote mutation. Without this flag the command is dry-run only.",
    )


def _add_content_args(parser: argparse.ArgumentParser, content_name: str = "content") -> None:
    parser.add_argument(f"--{content_name}", help=f"Inline {content_name} text.")
    parser.add_argument(
        f"--{content_name}-file",
        help=f"Read {content_name} text from a local file.",
    )


def _add_json_input_args(
    parser: argparse.ArgumentParser,
    name: str,
    *,
    required: bool = True,
) -> None:
    parser.add_argument(f"--{name}-json", help=f"Inline JSON for {name}.")
    parser.add_argument(f"--{name}-file", help=f"Read JSON for {name} from a local file.")
    parser.set_defaults(**{f"{name}_required": required})


def _resolve_text_input(args: argparse.Namespace, name: str) -> str:
    inline_value = getattr(args, name)
    file_value = getattr(args, f"{name}_file")
    if bool(inline_value) == bool(file_value):
        raise ValidationError(f"Provide exactly one of --{name} or --{name}-file.")
    if inline_value:
        return inline_value
    return Path(file_value).read_text(encoding="utf-8")


def _resolve_json_input(args: argparse.Namespace, name: str) -> dict[str, Any] | None:
    inline_value = getattr(args, f"{name}_json", None)
    file_value = getattr(args, f"{name}_file", None)
    required = getattr(args, f"{name}_required", True)
    if not inline_value and not file_value:
        if required:
            raise ValidationError(f"Provide one of --{name}-json or --{name}-file.")
        return None
    if inline_value and file_value:
        raise ValidationError(f"Provide only one of --{name}-json or --{name}-file.")
    payload = inline_value or Path(file_value).read_text(encoding="utf-8")
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValidationError(f"{name} input must decode to a JSON object.")
    return value


def _print_json(payload: dict[str, Any]) -> None:
    print(json.dumps(_jsonable(payload), indent=2, sort_keys=True))


def _jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return _jsonable(asdict(value))
    if isinstance(value, dict):
        return {str(key): _jsonable(inner) for key, inner in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
