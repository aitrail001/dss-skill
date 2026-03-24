"""CLI entrypoint for DSS operations."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from io import StringIO
from dataclasses import asdict, is_dataclass
import json
from pathlib import Path
import sys
from typing import Any

from .client import get_client
from .config import load_config
from .errors import ConfigError, DKUSkillError, DSSOperationError, ValidationError
from .services import (
    AgentsService,
    LibrariesService,
    ConnectionsService,
    DatasetsService,
    FlowService,
    JobsService,
    ManagedFoldersService,
    ProjectsService,
    RecipesService,
    ScenariosService,
    DashboardsService,
    DeploymentsService,
    PermissionsService,
    ToolsService,
    WebappsService,
    PluginsService,
)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "handler"):
        parser.print_help()
        return 1

    command_path = _build_command_path(args)
    try:
        result = args.handler(args)
    except (ConfigError, ValidationError, DKUSkillError, FileNotFoundError) as exc:
        _print_json(
            {
                "ok": False,
                "command": command_path,
                "error": _render_error(exc, command_path),
            }
        )
        return 2
    except Exception as exc:  # pragma: no cover
        _print_json(
            {
                "ok": False,
                "command": command_path,
                "error": _render_error(exc, command_path, include_context=True),
            }
        )
        return 3

    if isinstance(result, dict) and getattr(args, "mutating", False):
        result = _enrich_mutation_result(result, args, command_path)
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
    projects_get = projects_sub.add_parser("get", help="Get project metadata.")
    projects_get.add_argument("--project-key", required=True)
    projects_get.set_defaults(handler=_handle_projects_get)
    projects_settings = projects_sub.add_parser("settings", help="Project settings operations.")
    projects_settings_sub = projects_settings.add_subparsers(dest="projects_settings_command")
    projects_settings_get = projects_settings_sub.add_parser("get", help="Get raw project settings.")
    projects_settings_get.add_argument("--project-key", required=True)
    projects_settings_get.set_defaults(handler=_handle_projects_settings_get)
    projects_settings_patch = projects_settings_sub.add_parser(
        "patch", help="Patch raw project settings."
    )
    projects_settings_patch.add_argument("--project-key", required=True)
    _add_json_input_args(projects_settings_patch, "settings")
    _add_apply_flag(projects_settings_patch)
    projects_settings_patch.set_defaults(handler=_handle_projects_settings_patch)
    projects_members = projects_sub.add_parser("members", help="Get project membership summary.")
    projects_members.add_argument("--project-key", required=True)
    projects_members.set_defaults(handler=_handle_projects_members)
    projects_rename = projects_sub.add_parser("rename", help="Rename a project.")
    projects_rename.add_argument("--project-key", required=True)
    projects_rename.add_argument("--new-name", required=True)
    _add_apply_flag(projects_rename)
    projects_rename.set_defaults(handler=_handle_projects_rename)

    flow_parser = subparsers.add_parser("flow", help="Flow and partition operations.")
    flow_sub = flow_parser.add_subparsers(dest="flow_command")

    flow_list_partitions = flow_sub.add_parser("list-dataset-partitions", help="List dataset partitions.")
    _add_project_arg(flow_list_partitions)
    flow_list_partitions.add_argument("--dataset", required=True)
    flow_list_partitions.set_defaults(handler=_handle_flow_list_dataset_partitions)

    flow_clear_partition = flow_sub.add_parser("clear-partition", help="Clear one dataset partition.")
    _add_project_arg(flow_clear_partition)
    flow_clear_partition.add_argument("--dataset", required=True)
    flow_clear_partition.add_argument("--partition", required=True)
    _add_apply_flag(flow_clear_partition)
    flow_clear_partition.set_defaults(handler=_handle_flow_clear_partition)

    flow_links = flow_sub.add_parser("list-dataset-links", help="List dataset outgoing flow links.")
    _add_project_arg(flow_links)
    flow_links.add_argument("--dataset", required=True)
    flow_links.add_argument(
        "--as-type",
        choices=["listitems", "objects"],
        default="listitems",
        help="Return links as list items (default) or objects.",
    )
    flow_links.set_defaults(handler=_handle_flow_list_dataset_links)

    managed_folder_parser = subparsers.add_parser("managed-folder", help="Managed folder operations.")
    managed_folder_sub = managed_folder_parser.add_subparsers(dest="managed_folder_command")

    managed_folder_list = managed_folder_sub.add_parser("list", help="List managed folders.")
    _add_project_arg(managed_folder_list)
    managed_folder_list.add_argument(
        "--as-type",
        choices=["listitems", "objects"],
        default="listitems",
        help="Return managed folders as list items (default) or objects.",
    )
    managed_folder_list.set_defaults(handler=_handle_managed_folder_list)

    managed_folder_get = managed_folder_sub.add_parser("get", help="Get managed folder settings.")
    _add_project_arg(managed_folder_get)
    managed_folder_get.add_argument("--path", required=True)
    managed_folder_get.set_defaults(handler=_handle_managed_folder_get)

    managed_folder_patch = managed_folder_sub.add_parser("patch", help="Patch managed folder settings.")
    _add_project_arg(managed_folder_patch)
    managed_folder_patch.add_argument("--path", required=True)
    _add_json_input_args(managed_folder_patch, "patch")
    _add_apply_flag(managed_folder_patch)
    managed_folder_patch.set_defaults(handler=_handle_managed_folder_patch)

    connections_parser = subparsers.add_parser("connections", help="Connection inventory.")
    connections_sub = connections_parser.add_subparsers(dest="connections_command")

    connections_list = connections_sub.add_parser("list", help="List platform connections.")
    connections_list.add_argument("--no-include-details", action="store_false", dest="include_details")
    connections_list.set_defaults(include_details=True)
    connections_list.set_defaults(handler=_handle_connections_list)

    connections_get = connections_sub.add_parser("get", help="Get a connection by name.")
    connections_get.add_argument("--name", required=True)
    connections_get.set_defaults(handler=_handle_connections_get)

    jobs_parser = subparsers.add_parser("jobs", help="Job inspection and launch helpers.")
    jobs_sub = jobs_parser.add_subparsers(dest="jobs_command")

    jobs_list = jobs_sub.add_parser("list", help="List project jobs.")
    _add_project_arg(jobs_list)
    jobs_list.set_defaults(handler=_handle_jobs_list)

    jobs_get = jobs_sub.add_parser("get", help="Get job details.")
    _add_project_arg(jobs_get)
    jobs_get.add_argument("--job-id", required=True)
    jobs_get.set_defaults(handler=_handle_jobs_get)

    jobs_run = jobs_sub.add_parser("run", help="Run a recipe.")
    _add_project_arg(jobs_run)
    jobs_run.add_argument("--recipe", required=True)
    _add_apply_flag(jobs_run)
    jobs_run.set_defaults(handler=_handle_jobs_run)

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

    dataset_parser = subparsers.add_parser("dataset", help="Dataset operations.")
    dataset_sub = dataset_parser.add_subparsers(dest="dataset_command")

    dataset_list = dataset_sub.add_parser("list", help="List datasets.")
    _add_project_arg(dataset_list)
    dataset_list.add_argument(
        "--as-type",
        choices=["listitems", "objects"],
        default="listitems",
        help="Return datasets as list items (default) or objects.",
    )
    dataset_list.add_argument("--include-shared", action="store_true")
    dataset_list.add_argument("--tag", action="append", dest="tags")
    dataset_list.set_defaults(handler=_handle_dataset_list)

    dataset_get = dataset_sub.add_parser("get", help="Get dataset settings and schema.")
    _add_project_arg(dataset_get)
    dataset_get.add_argument("--dataset", required=True)
    dataset_get.set_defaults(handler=_handle_dataset_get)

    dataset_settings = dataset_sub.add_parser("settings", help="Get or patch dataset settings.")
    dataset_settings_sub = dataset_settings.add_subparsers(dest="dataset_settings_command")
    dataset_settings_get = dataset_settings_sub.add_parser("get", help="Get dataset raw settings.")
    _add_project_arg(dataset_settings_get)
    dataset_settings_get.add_argument("--dataset", required=True)
    dataset_settings_get.set_defaults(handler=_handle_dataset_settings_get)

    dataset_settings_patch = dataset_settings_sub.add_parser("patch", help="Patch dataset settings.")
    _add_project_arg(dataset_settings_patch)
    dataset_settings_patch.add_argument("--dataset", required=True)
    _add_json_input_args(dataset_settings_patch, "settings")
    _add_apply_flag(dataset_settings_patch)
    dataset_settings_patch.set_defaults(handler=_handle_dataset_settings_patch)

    dataset_schema = dataset_sub.add_parser("schema", help="Get or set dataset schema.")
    dataset_schema_sub = dataset_schema.add_subparsers(dest="dataset_schema_command")
    dataset_schema_get = dataset_schema_sub.add_parser("get", help="Get dataset schema.")
    _add_project_arg(dataset_schema_get)
    dataset_schema_get.add_argument("--dataset", required=True)
    dataset_schema_get.set_defaults(handler=_handle_dataset_schema_get)

    dataset_schema_set = dataset_schema_sub.add_parser("set", help="Set dataset schema.")
    _add_project_arg(dataset_schema_set)
    dataset_schema_set.add_argument("--dataset", required=True)
    _add_json_input_args(dataset_schema_set, "schema")
    _add_apply_flag(dataset_schema_set)
    dataset_schema_set.set_defaults(handler=_handle_dataset_schema_set)

    dataset_metadata = dataset_sub.add_parser("metadata", help="Get or set dataset metadata.")
    dataset_metadata_sub = dataset_metadata.add_subparsers(dest="dataset_metadata_command")
    dataset_metadata_get = dataset_metadata_sub.add_parser("get", help="Get dataset metadata.")
    _add_project_arg(dataset_metadata_get)
    dataset_metadata_get.add_argument("--dataset", required=True)
    dataset_metadata_get.set_defaults(handler=_handle_dataset_metadata_get)

    dataset_metadata_set = dataset_metadata_sub.add_parser("set", help="Set dataset metadata.")
    _add_project_arg(dataset_metadata_set)
    dataset_metadata_set.add_argument("--dataset", required=True)
    _add_json_input_args(dataset_metadata_set, "metadata")
    _add_apply_flag(dataset_metadata_set)
    dataset_metadata_set.set_defaults(handler=_handle_dataset_metadata_set)

    dataset_create = dataset_sub.add_parser("create", help="Create a dataset.")
    _add_project_arg(dataset_create)
    dataset_create.add_argument("--name", required=True)
    dataset_create.add_argument("--type", required=True, help="DSS dataset type, e.g. filesystem.")
    _add_json_input_args(dataset_create, "params", required=False)
    dataset_create.add_argument("--format-type")
    _add_json_input_args(dataset_create, "format-params", required=False)
    _add_apply_flag(dataset_create)
    dataset_create.set_defaults(handler=_handle_dataset_create)

    dataset_create_managed = dataset_sub.add_parser("create-managed", help="Create a managed dataset via builder.")
    _add_project_arg(dataset_create_managed)
    dataset_create_managed.add_argument("--name", required=True)
    dataset_create_managed.add_argument("--connection", required=True)
    dataset_create_managed.add_argument("--type-option-id")
    dataset_create_managed.add_argument("--format-option-id")
    dataset_create_managed.add_argument("--copy-from")
    dataset_create_managed.add_argument("--overwrite", action="store_true")
    _add_apply_flag(dataset_create_managed)
    dataset_create_managed.set_defaults(handler=_handle_dataset_create_managed)

    dataset_create_fslike = dataset_sub.add_parser("create-fslike", help="Create an filesystem-like dataset.")
    _add_project_arg(dataset_create_fslike)
    dataset_create_fslike.add_argument("--name", required=True)
    dataset_create_fslike.add_argument("--type", required=True)
    dataset_create_fslike.add_argument("--connection", required=True)
    dataset_create_fslike.add_argument("--path-in-connection", required=True)
    dataset_create_fslike.add_argument("--extra-param", action="append", default=[])
    _add_apply_flag(dataset_create_fslike)
    dataset_create_fslike.set_defaults(handler=_handle_dataset_create_fslike)

    dataset_create_sql = dataset_sub.add_parser("create-sql-table", help="Create a SQL table dataset.")
    _add_project_arg(dataset_create_sql)
    dataset_create_sql.add_argument("--name", required=True)
    dataset_create_sql.add_argument("--type", required=True, help="DSS datasource type, e.g. SQL")
    dataset_create_sql.add_argument("--connection", required=True)
    dataset_create_sql.add_argument("--table", required=True)
    dataset_create_sql.add_argument("--schema", required=True)
    dataset_create_sql.add_argument("--catalog")
    _add_apply_flag(dataset_create_sql)
    dataset_create_sql.set_defaults(handler=_handle_dataset_create_sql_table)

    dataset_create_s3 = dataset_sub.add_parser("create-s3", help="Create an S3 dataset.")
    _add_project_arg(dataset_create_s3)
    dataset_create_s3.add_argument("--name", required=True)
    dataset_create_s3.add_argument("--connection", required=True)
    dataset_create_s3.add_argument("--path-in-connection", required=True)
    dataset_create_s3.add_argument("--bucket")
    _add_apply_flag(dataset_create_s3)
    dataset_create_s3.set_defaults(handler=_handle_dataset_create_s3)

    dataset_create_gcs = dataset_sub.add_parser("create-gcs", help="Create a GCS dataset.")
    _add_project_arg(dataset_create_gcs)
    dataset_create_gcs.add_argument("--name", required=True)
    dataset_create_gcs.add_argument("--connection", required=True)
    dataset_create_gcs.add_argument("--path-in-connection", required=True)
    dataset_create_gcs.add_argument("--bucket")
    _add_apply_flag(dataset_create_gcs)
    dataset_create_gcs.set_defaults(handler=_handle_dataset_create_gcs)

    dataset_create_azure = dataset_sub.add_parser("create-azure-blob", help="Create an Azure Blob dataset.")
    _add_project_arg(dataset_create_azure)
    dataset_create_azure.add_argument("--name", required=True)
    dataset_create_azure.add_argument("--connection", required=True)
    dataset_create_azure.add_argument("--path-in-connection", required=True)
    dataset_create_azure.add_argument("--container")
    _add_apply_flag(dataset_create_azure)
    dataset_create_azure.set_defaults(handler=_handle_dataset_create_azure_blob)

    dataset_copy_to = dataset_sub.add_parser("copy-to", help="Copy dataset contents.")
    _add_project_arg(dataset_copy_to)
    dataset_copy_to.add_argument("--dataset", required=True)
    dataset_copy_to.add_argument("--target", required=True)
    dataset_copy_to.add_argument("--no-sync-schema", action="store_true")
    dataset_copy_to.add_argument("--write-mode", default="OVERWRITE")
    _add_apply_flag(dataset_copy_to)
    dataset_copy_to.set_defaults(handler=_handle_dataset_copy_to)

    dataset_clear = dataset_sub.add_parser("clear", help="Clear a dataset.")
    _add_project_arg(dataset_clear)
    dataset_clear.add_argument("--dataset", required=True)
    dataset_clear.add_argument("--partitions")
    _add_apply_flag(dataset_clear)
    dataset_clear.set_defaults(handler=_handle_dataset_clear)

    dataset_upload_file = dataset_sub.add_parser("upload-file", help="Upload a file into a dataset.")
    _add_project_arg(dataset_upload_file)
    dataset_upload_file.add_argument("--dataset", required=True)
    dataset_upload_file.add_argument("--file", required=True)
    dataset_upload_file.add_argument("--filename", required=True)
    _add_apply_flag(dataset_upload_file)
    dataset_upload_file.set_defaults(handler=_handle_dataset_upload_file)

    dataset_definition = dataset_sub.add_parser("definition", help="Get or set dataset definition.")
    dataset_definition_sub = dataset_definition.add_subparsers(dest="dataset_definition_command")
    dataset_definition_get = dataset_definition_sub.add_parser("get", help="Get dataset definition.")
    _add_project_arg(dataset_definition_get)
    dataset_definition_get.add_argument("--dataset", required=True)
    dataset_definition_get.set_defaults(handler=_handle_dataset_definition_get)

    dataset_definition_set = dataset_definition_sub.add_parser("set", help="Set dataset definition.")
    _add_project_arg(dataset_definition_set)
    dataset_definition_set.add_argument("--dataset", required=True)
    _add_json_input_args(dataset_definition_set, "definition")
    _add_apply_flag(dataset_definition_set)
    dataset_definition_set.set_defaults(handler=_handle_dataset_definition_set)

    dataset_build = dataset_sub.add_parser("build", help="Build a dataset.")
    _add_project_arg(dataset_build)
    dataset_build.add_argument("--dataset", required=True)
    dataset_build.add_argument("--job-type", default="NON_RECURSIVE_FORCED_BUILD")
    dataset_build.add_argument("--partitions")
    dataset_build.add_argument("--no-wait", action="store_true")
    dataset_build.add_argument("--no-fail", action="store_true")
    _add_apply_flag(dataset_build)
    dataset_build.set_defaults(handler=_handle_dataset_build)

    dataset_delete = dataset_sub.add_parser("delete", help="Delete a dataset.")
    _add_project_arg(dataset_delete)
    dataset_delete.add_argument("--dataset", required=True)
    dataset_delete.add_argument("--drop-data", action="store_true")
    _add_apply_flag(dataset_delete)
    dataset_delete.set_defaults(handler=_handle_dataset_delete)

    recipe_parser = subparsers.add_parser("recipe", help="Recipe operations.")
    recipe_sub = recipe_parser.add_subparsers(dest="recipe_command")
    recipe_list = recipe_sub.add_parser("list", help="List recipes.")
    _add_project_arg(recipe_list)
    recipe_list.add_argument(
        "--as-type",
        choices=["listitems", "objects"],
        default="listitems",
        help="Return recipes as list items (default) or objects.",
    )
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
    recipe_run.add_argument("--job-type", default="NON_RECURSIVE_FORCED_BUILD")
    recipe_run.add_argument("--partitions")
    recipe_run.add_argument("--no-fail", action="store_true")
    recipe_run.add_argument("--no-wait", action="store_true")
    _add_apply_flag(recipe_run)
    recipe_run.set_defaults(handler=_handle_recipe_run)

    recipe_delete = recipe_sub.add_parser("delete", help="Delete a recipe.")
    _add_project_arg(recipe_delete)
    recipe_delete.add_argument("--recipe", required=True)
    _add_apply_flag(recipe_delete)
    recipe_delete.set_defaults(handler=_handle_recipe_delete)

    recipe_settings = recipe_sub.add_parser("settings", help="Recipe settings operations.")
    recipe_settings_sub = recipe_settings.add_subparsers(dest="recipe_settings_command")
    recipe_settings_get = recipe_settings_sub.add_parser("get", help="Get recipe settings payload.")
    _add_project_arg(recipe_settings_get)
    recipe_settings_get.add_argument("--recipe", required=True)
    recipe_settings_get.set_defaults(handler=_handle_recipe_settings_get)

    recipe_settings_patch = recipe_settings_sub.add_parser("patch", help="Patch recipe settings JSON.")
    _add_project_arg(recipe_settings_patch)
    recipe_settings_patch.add_argument("--recipe", required=True)
    _add_json_input_args(recipe_settings_patch, "settings")
    _add_apply_flag(recipe_settings_patch)
    recipe_settings_patch.set_defaults(handler=_handle_recipe_settings_patch)

    recipe_has_input = recipe_settings_sub.add_parser("has-input", help="Check whether input is used by recipe.")
    _add_project_arg(recipe_has_input)
    recipe_has_input.add_argument("--recipe", required=True)
    recipe_has_input.add_argument("--input", required=True)
    recipe_has_input.set_defaults(handler=_handle_recipe_has_input)

    recipe_replace_input = recipe_settings_sub.add_parser(
        "replace-input",
        help="Replace one recipe input with another.",
    )
    _add_project_arg(recipe_replace_input)
    recipe_replace_input.add_argument("--recipe", required=True)
    recipe_replace_input.add_argument("--old-input", required=True)
    recipe_replace_input.add_argument("--new-input", required=True)
    _add_apply_flag(recipe_replace_input)
    recipe_replace_input.set_defaults(handler=_handle_recipe_replace_input)

    recipe_set_code_env = recipe_settings_sub.add_parser(
        "set-code-env",
        help="Set the recipe code environment.",
    )
    _add_project_arg(recipe_set_code_env)
    recipe_set_code_env.add_argument("--recipe", required=True)
    recipe_set_code_env.add_argument("--inherit", action="store_true", dest="inherit", default=None)
    recipe_set_code_env.add_argument("--no-inherit", action="store_false", dest="inherit")
    recipe_set_code_env.add_argument("--code-env")
    recipe_set_code_env.add_argument("--use-builtin", action="store_true")
    _add_apply_flag(recipe_set_code_env)
    recipe_set_code_env.set_defaults(handler=_handle_recipe_set_code_env)

    recipe_schema = recipe_sub.add_parser("schema-updates", help="Inspect or apply recipe schema updates.")
    _add_project_arg(recipe_schema)
    recipe_schema.add_argument("--recipe", required=True)
    _add_apply_flag(recipe_schema)
    recipe_schema.set_defaults(handler=_handle_recipe_schema_updates)

    scenario_parser = subparsers.add_parser("scenario", help="Scenario operations.")
    scenario_sub = scenario_parser.add_subparsers(dest="scenario_command")
    scenario_list = scenario_sub.add_parser("list", help="List scenarios.")
    _add_project_arg(scenario_list)
    scenario_list.add_argument(
        "--as-type",
        choices=["listitems", "objects"],
        default="listitems",
        help="Return scenarios as list items (default) or objects.",
    )
    scenario_list.set_defaults(handler=_handle_scenario_list)

    scenario_get = scenario_sub.add_parser("get", help="Get scenario status and settings.")
    _add_project_arg(scenario_get)
    scenario_get.add_argument("--scenario", required=True)
    scenario_get.set_defaults(handler=_handle_scenario_get)

    scenario_status = scenario_sub.add_parser("status", help="Get scenario status.")
    _add_project_arg(scenario_status)
    scenario_status.add_argument("--scenario", required=True)
    scenario_status.set_defaults(handler=_handle_scenario_status)

    scenario_settings = scenario_sub.add_parser("settings", help="Get scenario settings.")
    _add_project_arg(scenario_settings)
    scenario_settings.add_argument("--scenario", required=True)
    scenario_settings.set_defaults(handler=_handle_scenario_settings)

    scenario_run = scenario_sub.add_parser("run-and-wait", help="Run a scenario and wait.")
    _add_project_arg(scenario_run)
    scenario_run.add_argument("--scenario")
    _add_json_input_args(scenario_run, "params")
    scenario_run.add_argument("--no-fail", action="store_true")
    _add_apply_flag(scenario_run)
    scenario_run.set_defaults(handler=_handle_scenario_run_and_wait)

    scenario_run_nowait = scenario_sub.add_parser("run", help="Run a scenario without waiting.")
    _add_project_arg(scenario_run_nowait)
    scenario_run_nowait.add_argument("--scenario", required=True)
    _add_json_input_args(scenario_run_nowait, "params", required=False)
    _add_apply_flag(scenario_run_nowait)
    scenario_run_nowait.set_defaults(handler=_handle_scenario_run)

    scenario_last_runs = scenario_sub.add_parser("last-runs", help="Get recent scenario runs.")
    _add_project_arg(scenario_last_runs)
    scenario_last_runs.add_argument("--scenario", required=True)
    scenario_last_runs.add_argument("--limit", type=int, default=10)
    scenario_last_runs.add_argument("--only-finished-runs", action="store_true")
    scenario_last_runs.set_defaults(handler=_handle_scenario_last_runs)

    scenario_last_finished = scenario_sub.add_parser("last-finished", help="Get last finished run.")
    _add_project_arg(scenario_last_finished)
    scenario_last_finished.add_argument("--scenario", required=True)
    scenario_last_finished.set_defaults(handler=_handle_scenario_last_finished)

    scenario_last_successful = scenario_sub.add_parser("last-successful", help="Get last successful run.")
    _add_project_arg(scenario_last_successful)
    scenario_last_successful.add_argument("--scenario", required=True)
    scenario_last_successful.set_defaults(handler=_handle_scenario_last_successful)

    scenario_current_run = scenario_sub.add_parser("current-run", help="Get current running run.")
    _add_project_arg(scenario_current_run)
    scenario_current_run.add_argument("--scenario", required=True)
    scenario_current_run.set_defaults(handler=_handle_scenario_current_run)

    scenario_get_run = scenario_sub.add_parser("get-run", help="Get a specific run by id.")
    _add_project_arg(scenario_get_run)
    scenario_get_run.add_argument("--scenario", required=True)
    scenario_get_run.add_argument("--run-id", required=True)
    scenario_get_run.set_defaults(handler=_handle_scenario_get_run)

    scenario_average_duration = scenario_sub.add_parser("average-duration", help="Get average run duration.")
    _add_project_arg(scenario_average_duration)
    scenario_average_duration.add_argument("--scenario", required=True)
    scenario_average_duration.add_argument("--limit", type=int, default=3)
    scenario_average_duration.set_defaults(handler=_handle_scenario_average_duration)

    scenario_create = scenario_sub.add_parser("create", help="Create a scenario.")
    _add_project_arg(scenario_create)
    scenario_create.add_argument("--name", required=True)
    scenario_create.add_argument("--type", required=True, choices=["step_based", "custom_python"])
    _add_json_input_args(scenario_create, "definition", required=False)
    _add_apply_flag(scenario_create)
    scenario_create.set_defaults(handler=_handle_scenario_create)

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

    webapp_request = webapp_sub.add_parser(
        "request",
        help="Call a webapp backend path with GET/POST/etc.",
    )
    _add_project_arg(webapp_request)
    webapp_request.add_argument("--webapp", required=True)
    webapp_request.add_argument("--path", required=True)
    webapp_request.add_argument(
        "--method",
        choices=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
        default="GET",
    )
    webapp_request.add_argument("--timeout", type=int)
    _add_json_input_args(webapp_request, "payload", required=False)
    _add_apply_flag(webapp_request)
    webapp_request.set_defaults(handler=_handle_webapp_request)

    deployment_parser = subparsers.add_parser("deployment", help="Deployment operations.")
    deployment_sub = deployment_parser.add_subparsers(dest="deployment_command")
    deployment_list = deployment_sub.add_parser("list", help="List deployment applications.")
    _add_project_arg(deployment_list)
    deployment_list.set_defaults(handler=_handle_deployment_list)

    deployment_get = deployment_sub.add_parser("get", help="Get deployment details.")
    _add_project_arg(deployment_get)
    deployment_get.add_argument("--application", required=True)
    deployment_get.set_defaults(handler=_handle_deployment_get)

    deployment_set_status = deployment_sub.add_parser("set-status", help="Update deployment status.")
    _add_project_arg(deployment_set_status)
    deployment_set_status.add_argument("--application", required=True)
    deployment_set_status.add_argument("--status", required=True)
    _add_apply_flag(deployment_set_status)
    deployment_set_status.set_defaults(handler=_handle_deployment_set_status)

    dashboard_parser = subparsers.add_parser("dashboard", help="Dashboard operations.")
    dashboard_sub = dashboard_parser.add_subparsers(dest="dashboard_command")
    dashboard_list = dashboard_sub.add_parser("list", help="List dashboards.")
    _add_project_arg(dashboard_list)
    dashboard_list.set_defaults(handler=_handle_dashboard_list)

    dashboard_get = dashboard_sub.add_parser("get", help="Get dashboard metadata.")
    _add_project_arg(dashboard_get)
    dashboard_get.add_argument("--dashboard", required=True)
    dashboard_get.set_defaults(handler=_handle_dashboard_get)

    dashboard_set_tags = dashboard_sub.add_parser("set-tags", help="Set dashboard tags.")
    _add_project_arg(dashboard_set_tags)
    dashboard_set_tags.add_argument("--dashboard", required=True)
    _add_json_input_args(dashboard_set_tags, "tags", expect_list=True, required=True)
    _add_apply_flag(dashboard_set_tags)
    dashboard_set_tags.set_defaults(handler=_handle_dashboard_set_tags)

    permissions_parser = subparsers.add_parser("permissions", help="Project permission operations.")
    permissions_sub = permissions_parser.add_subparsers(dest="permissions_command")
    permissions_list = permissions_sub.add_parser("list", help="List permissions.")
    _add_project_arg(permissions_list)
    permissions_list.set_defaults(handler=_handle_permissions_list)

    permissions_get = permissions_sub.add_parser("get", help="Get a permission entry.")
    _add_project_arg(permissions_get)
    permissions_get.add_argument("--permission", required=True)
    permissions_get.set_defaults(handler=_handle_permissions_get)

    permissions_patch = permissions_sub.add_parser("patch", help="Patch permission payload.")
    _add_project_arg(permissions_patch)
    permissions_patch.add_argument("--permission", required=True)
    _add_json_input_args(permissions_patch, "patch")
    _add_apply_flag(permissions_patch)
    permissions_patch.set_defaults(handler=_handle_permissions_patch)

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
        choices=["PYTHON_AGENT", "TOOLS_USING_AGENT", "STRUCTURED_AGENT", "PLUGIN_AGENT"],
    )
    agent_create.add_argument("--plugin-agent-type")
    _add_apply_flag(agent_create)
    agent_create.set_defaults(handler=_handle_agent_create)

    agent_list_llms = agent_sub.add_parser("list-llms", help="List LLM entries visible to project.")
    _add_project_arg(agent_list_llms)
    agent_list_llms.add_argument("--purpose")
    agent_list_llms.add_argument("--only-agent-ids", action="store_true")
    agent_list_llms.set_defaults(handler=_handle_agent_list_llms)

    agent_list_versions = agent_sub.add_parser("list-versions", help="List an agent's versions.")
    _add_project_arg(agent_list_versions)
    agent_list_versions.add_argument("--agent", required=True)
    agent_list_versions.set_defaults(handler=_handle_agent_list_versions)

    agent_get_version_settings = agent_sub.add_parser(
        "get-version-settings",
        help="Get version settings for an agent.",
    )
    _add_project_arg(agent_get_version_settings)
    agent_get_version_settings.add_argument("--agent", required=True)
    agent_get_version_settings.add_argument("--version-id")
    agent_get_version_settings.set_defaults(handler=_handle_agent_get_version_settings)

    agent_set_version_llm = agent_sub.add_parser(
        "set-version-llm",
        help="Set an agent version llm_id and save.",
    )
    _add_project_arg(agent_set_version_llm)
    agent_set_version_llm.add_argument("--agent", required=True)
    agent_set_version_llm.add_argument("--version-id")
    agent_set_version_llm.add_argument("--llm-id", required=True)
    _add_apply_flag(agent_set_version_llm)
    agent_set_version_llm.set_defaults(handler=_handle_agent_set_version_llm)

    agent_add_tool_to_version = agent_sub.add_parser(
        "add-tool-to-version",
        help="Attach a tool to an agent version.",
    )
    _add_project_arg(agent_add_tool_to_version)
    agent_add_tool_to_version.add_argument("--agent", required=True)
    agent_add_tool_to_version.add_argument("--version-id")
    agent_add_tool_to_version.add_argument("--tool-id", required=True)
    _add_apply_flag(agent_add_tool_to_version)
    agent_add_tool_to_version.set_defaults(handler=_handle_agent_add_tool_to_version)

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
    _add_json_input_args(agent_query, "memory-fragment", required=False)
    _add_json_input_args(agent_query, "tool-calls", required=False, expect_list=True)
    _add_json_input_args(agent_query, "tool-validation-request", required=False)
    _add_json_input_args(agent_query, "tool-validation-response", required=False)
    agent_query.set_defaults(handler=_handle_agent_query)

    agent_status = agent_sub.add_parser("status", help="Get agent status.")
    _add_project_arg(agent_status)
    agent_status.add_argument("--agent", required=True)
    agent_status.add_argument("--version-id")
    agent_status.set_defaults(handler=_handle_agent_status)

    agent_wake = agent_sub.add_parser("wake-up", help="Wake an agent up.")
    _add_project_arg(agent_wake)
    agent_wake.add_argument("--agent", required=True)
    agent_wake.add_argument("--version-id")
    _add_apply_flag(agent_wake)
    agent_wake.set_defaults(handler=_handle_agent_wake_up)

    agent_shutdown = agent_sub.add_parser("shutdown", help="Shut an agent down.")
    _add_project_arg(agent_shutdown)
    agent_shutdown.add_argument("--agent", required=True)
    agent_shutdown.add_argument("--version-id")
    agent_shutdown.add_argument("--force", action="store_true")
    _add_apply_flag(agent_shutdown)
    agent_shutdown.set_defaults(handler=_handle_agent_shutdown)

    agent_delete = agent_sub.add_parser("delete", help="Delete an agent.")
    _add_project_arg(agent_delete)
    agent_delete.add_argument("--agent", required=True)
    _add_apply_flag(agent_delete)
    agent_delete.set_defaults(handler=_handle_agent_delete)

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
    _add_json_input_args(tool_run, "memory-fragment", required=False)
    _add_json_input_args(
        tool_run,
        "tool-validation-request",
        required=False,
        expect_list=True,
    )
    _add_json_input_args(
        tool_run,
        "tool-validation-response",
        required=False,
        expect_list=True,
    )
    tool_run.set_defaults(handler=_handle_tool_run)

    tool_delete = tool_sub.add_parser("delete", help="Delete a tool.")
    _add_project_arg(tool_delete)
    tool_delete.add_argument("--tool", required=True)
    _add_apply_flag(tool_delete)
    tool_delete.set_defaults(handler=_handle_tool_delete)

    tool_describe = tool_sub.add_parser("describe", help="Describe a tool call before executing.")
    _add_project_arg(tool_describe)
    tool_describe.add_argument("--tool", required=True)
    tool_describe.add_argument("--input", required=True)
    tool_describe.add_argument("--subtool-name")
    _add_json_input_args(tool_describe, "descriptor")
    _add_json_input_args(tool_describe, "context", required=False)
    tool_describe.set_defaults(handler=_handle_tool_describe)

    plugin_parser = subparsers.add_parser("plugin", help="DSS plugin operations.")
    plugin_sub = plugin_parser.add_subparsers(dest="plugin_command")
    plugin_list = plugin_sub.add_parser("list", help="List installed plugins.")
    plugin_list.set_defaults(handler=_handle_plugin_list)

    plugin_get = plugin_sub.add_parser("get", help="Get plugin settings payload.")
    plugin_get.add_argument("--plugin-id", required=True)
    plugin_get.set_defaults(handler=_handle_plugin_get)

    plugin_delete = plugin_sub.add_parser("delete", help="Delete a plugin.")
    plugin_delete.add_argument("--plugin-id", required=True)
    plugin_delete.add_argument("--force", action="store_true")
    _add_apply_flag(plugin_delete)
    plugin_delete.set_defaults(handler=_handle_plugin_delete)

    plugin_install_store = plugin_sub.add_parser("install-store", help="Install plugin from Dataiku plugin store.")
    plugin_install_store.add_argument("--plugin-id", required=True)
    plugin_install_store.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_install_store)
    plugin_install_store.set_defaults(handler=_handle_plugin_install_store)

    plugin_install_git = plugin_sub.add_parser("install-git", help="Install plugin from a git repository.")
    plugin_install_git.add_argument("--repository-url", required=True)
    plugin_install_git.add_argument("--checkout", default="master")
    plugin_install_git.add_argument("--subpath")
    plugin_install_git.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_install_git)
    plugin_install_git.set_defaults(handler=_handle_plugin_install_git)

    plugin_install_archive = plugin_sub.add_parser(
        "install-archive",
        help="Install plugin from a local archive file.",
    )
    plugin_install_archive.add_argument("--archive-file", required=True)
    plugin_install_archive.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_install_archive)
    plugin_install_archive.set_defaults(handler=_handle_plugin_install_archive)

    plugin_settings = plugin_sub.add_parser("settings", help="Read or patch plugin settings.")
    plugin_settings_sub = plugin_settings.add_subparsers(dest="plugin_settings_command")
    plugin_settings_get = plugin_settings_sub.add_parser("get", help="Get plugin settings payload.")
    plugin_settings_get.add_argument("--plugin-id", required=True)
    plugin_settings_get.set_defaults(handler=_handle_plugin_settings_get)
    plugin_settings_patch = plugin_settings_sub.add_parser("patch", help="Patch plugin settings payload.")
    plugin_settings_patch.add_argument("--plugin-id", required=True)
    _add_json_input_args(plugin_settings_patch, "patch")
    _add_apply_flag(plugin_settings_patch)
    plugin_settings_patch.set_defaults(handler=_handle_plugin_settings_patch)

    plugin_project_settings = plugin_sub.add_parser(
        "project-settings",
        help="Read or patch project-level plugin settings.",
    )
    plugin_project_settings_sub = plugin_project_settings.add_subparsers(
        dest="plugin_project_settings_command"
    )
    plugin_project_settings_get = plugin_project_settings_sub.add_parser(
        "get",
        help="Get project-level settings for a plugin.",
    )
    plugin_project_settings_get.add_argument("--plugin-id", required=True)
    plugin_project_settings_get.add_argument("--project-key")
    plugin_project_settings_get.set_defaults(handler=_handle_plugin_project_settings_get)
    plugin_project_settings_patch = plugin_project_settings_sub.add_parser(
        "patch",
        help="Patch project-level plugin settings.",
    )
    plugin_project_settings_patch.add_argument("--plugin-id", required=True)
    plugin_project_settings_patch.add_argument("--project-key")
    _add_json_input_args(plugin_project_settings_patch, "patch")
    _add_apply_flag(plugin_project_settings_patch)
    plugin_project_settings_patch.set_defaults(handler=_handle_plugin_project_settings_patch)

    plugin_usages = plugin_sub.add_parser("usages", help="List where the plugin is used.")
    plugin_usages.add_argument("--plugin-id", required=True)
    plugin_usages.add_argument("--project", help="Optional project key for project-scoped usage.")
    plugin_usages.set_defaults(handler=_handle_plugin_usages)

    plugin_files = plugin_sub.add_parser("files", help="Inspect and edit plugin package files.")
    plugin_files_sub = plugin_files.add_subparsers(dest="plugin_files_command")
    plugin_files_list = plugin_files_sub.add_parser("list", help="List plugin files.")
    plugin_files_list.add_argument("--plugin-id", required=True)
    plugin_files_list.set_defaults(handler=_handle_plugin_files_list)
    plugin_files_get = plugin_files_sub.add_parser("get", help="Read plugin file content.")
    plugin_files_get.add_argument("--plugin-id", required=True)
    plugin_files_get.add_argument("--path", required=True)
    plugin_files_get.set_defaults(handler=_handle_plugin_files_get)
    plugin_files_put = plugin_files_sub.add_parser("put", help="Upload plugin file content.")
    plugin_files_put.add_argument("--plugin-id", required=True)
    plugin_files_put.add_argument("--path", required=True)
    _add_content_args(plugin_files_put, content_name="content")
    _add_apply_flag(plugin_files_put)
    plugin_files_put.set_defaults(handler=_handle_plugin_files_put)
    plugin_files_rename = plugin_files_sub.add_parser("rename", help="Rename a plugin file.")
    plugin_files_rename.add_argument("--plugin-id", required=True)
    plugin_files_rename.add_argument("--path", required=True)
    plugin_files_rename.add_argument("--new-name", required=True)
    _add_apply_flag(plugin_files_rename)
    plugin_files_rename.set_defaults(handler=_handle_plugin_files_rename)
    plugin_files_move = plugin_files_sub.add_parser("move", help="Move a plugin file.")
    plugin_files_move.add_argument("--plugin-id", required=True)
    plugin_files_move.add_argument("--path", required=True)
    plugin_files_move.add_argument("--new-path", required=True)
    _add_apply_flag(plugin_files_move)
    plugin_files_move.set_defaults(handler=_handle_plugin_files_move)

    plugin_code_env = plugin_sub.add_parser("code-env", help="Plugin code environment lifecycle.")
    plugin_code_env_sub = plugin_code_env.add_subparsers(dest="plugin_code_env_command")
    plugin_code_env_set = plugin_code_env_sub.add_parser("set", help="Set default plugin code environment.")
    plugin_code_env_set.add_argument("--plugin-id", required=True)
    plugin_code_env_set.add_argument("--code-env", required=True)
    _add_apply_flag(plugin_code_env_set)
    plugin_code_env_set.set_defaults(handler=_handle_plugin_set_code_env)
    plugin_code_env_create = plugin_code_env_sub.add_parser("create", help="Create plugin code environment.")
    plugin_code_env_create.add_argument("--plugin-id", required=True)
    plugin_code_env_create.add_argument("--python-interpreter")
    plugin_code_env_create.add_argument("--conda", action="store_true")
    plugin_code_env_create.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_code_env_create)
    plugin_code_env_create.set_defaults(handler=_handle_plugin_create_code_env)
    plugin_code_env_update = plugin_code_env_sub.add_parser("update", help="Update plugin code environment.")
    plugin_code_env_update.add_argument("--plugin-id", required=True)
    plugin_code_env_update.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_code_env_update)
    plugin_code_env_update.set_defaults(handler=_handle_plugin_update_code_env)

    plugin_update = plugin_sub.add_parser("update", help="Update installed plugin payload.")
    plugin_update_sub = plugin_update.add_subparsers(dest="plugin_update_command")
    plugin_update_store = plugin_update_sub.add_parser("store", help="Update plugin from plugin store.")
    plugin_update_store.add_argument("--plugin-id", required=True)
    plugin_update_store.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_update_store)
    plugin_update_store.set_defaults(handler=_handle_plugin_update_from_store)
    plugin_update_git = plugin_update_sub.add_parser("git", help="Update plugin from git repository.")
    plugin_update_git.add_argument("--plugin-id", required=True)
    plugin_update_git.add_argument("--repository-url", required=True)
    plugin_update_git.add_argument("--checkout", default="master")
    plugin_update_git.add_argument("--subpath")
    plugin_update_git.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_update_git)
    plugin_update_git.set_defaults(handler=_handle_plugin_update_from_git)
    plugin_update_zip = plugin_update_sub.add_parser("zip", help="Update plugin from archive.")
    plugin_update_zip.add_argument("--plugin-id", required=True)
    plugin_update_zip.add_argument("--archive-file", required=True)
    plugin_update_zip.add_argument("--wait", action="store_true")
    _add_apply_flag(plugin_update_zip)
    plugin_update_zip.set_defaults(handler=_handle_plugin_update_from_zip)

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


def _handle_projects_get(args: argparse.Namespace) -> dict[str, Any]:
    service = ProjectsService(_load_client(args))
    return service.get(args.project_key)


def _handle_projects_settings_get(args: argparse.Namespace) -> dict[str, Any]:
    service = ProjectsService(_load_client(args))
    return service.settings(args.project_key)


def _handle_projects_settings_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = ProjectsService(_load_client(args))
    patch = _resolve_json_input(args, "settings")
    return service.patch_settings(args.project_key, patch, dry_run=not args.apply)


def _handle_projects_members(args: argparse.Namespace) -> dict[str, Any]:
    service = ProjectsService(_load_client(args))
    return service.members(args.project_key)


def _handle_projects_rename(args: argparse.Namespace) -> dict[str, Any]:
    service = ProjectsService(_load_client(args))
    return service.rename(args.project_key, new_name=args.new_name, dry_run=not args.apply)


def _handle_flow_list_dataset_partitions(args: argparse.Namespace) -> dict[str, Any]:
    service = FlowService(_load_project(args))
    return service.list_dataset_partitions(args.dataset)


def _handle_flow_clear_partition(args: argparse.Namespace) -> dict[str, Any]:
    service = FlowService(_load_project(args))
    return service.clear_partition(args.dataset, args.partition, dry_run=not args.apply)


def _handle_flow_list_dataset_links(args: argparse.Namespace) -> dict[str, Any]:
    service = FlowService(_load_project(args))
    return service.list_datasets_links(args.dataset, as_type=args.as_type)


def _handle_managed_folder_list(args: argparse.Namespace) -> dict[str, Any]:
    service = ManagedFoldersService(_load_project(args))
    return service.list(as_type=args.as_type)


def _handle_managed_folder_get(args: argparse.Namespace) -> dict[str, Any]:
    service = ManagedFoldersService(_load_project(args))
    return service.get(args.path)


def _handle_managed_folder_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = ManagedFoldersService(_load_project(args))
    patch_data = _resolve_json_input(args, "patch")
    return service.patch(args.path, patch_data, dry_run=not args.apply)


def _handle_connections_list(args: argparse.Namespace) -> dict[str, Any]:
    service = ConnectionsService(_load_client(args))
    return service.list(include_details=bool(args.include_details))


def _handle_connections_get(args: argparse.Namespace) -> dict[str, Any]:
    service = ConnectionsService(_load_client(args))
    return service.get(args.name)


def _handle_jobs_list(args: argparse.Namespace) -> dict[str, Any]:
    service = JobsService(_load_project(args))
    return service.list()


def _handle_jobs_get(args: argparse.Namespace) -> dict[str, Any]:
    service = JobsService(_load_project(args))
    return service.get(args.job_id)


def _handle_jobs_run(args: argparse.Namespace) -> dict[str, Any]:
    service = JobsService(_load_project(args))
    return service.run(args.recipe, dry_run=not args.apply)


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


def _handle_dataset_list(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.list(as_type=args.as_type, include_shared=args.include_shared, tags=args.tags)


def _handle_dataset_get(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.get(args.dataset)


def _handle_dataset_settings_get(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.get_settings(args.dataset)


def _handle_dataset_settings_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    patch_data = _resolve_json_input(args, "settings")
    if patch_data is None:
        raise ValidationError("settings patch is required.")
    return service.patch_settings(args.dataset, patch_data, dry_run=not args.apply)


def _handle_dataset_schema_get(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.get_schema(args.dataset)


def _handle_dataset_schema_set(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    schema = _resolve_json_input(args, "schema")
    if schema is None:
        raise ValidationError("schema payload is required.")
    return service.set_schema(args.dataset, schema, dry_run=not args.apply)


def _handle_dataset_metadata_get(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.get_metadata(args.dataset)


def _handle_dataset_metadata_set(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    metadata = _resolve_json_input(args, "metadata")
    if metadata is None:
        raise ValidationError("metadata payload is required.")
    return service.set_metadata(args.dataset, metadata, dry_run=not args.apply)


def _handle_dataset_create(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    params = _resolve_json_input(args, "params", required=False)
    format_params = _resolve_json_input(args, "format-params", required=False)
    return service.create(
        args.name,
        dataset_type=args.type,
        params=params,
        format_type=args.format_type,
        format_params=format_params,
        dry_run=not args.apply,
    )


def _handle_dataset_create_managed(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.create_managed(
        args.name,
        connection=args.connection,
        type_option_id=args.type_option_id,
        format_option_id=args.format_option_id,
        copy_partitioning_from=args.copy_from,
        overwrite=args.overwrite,
        dry_run=not args.apply,
    )


def _handle_dataset_create_fslike(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    extra_params = {}
    for entry in args.extra_param:
        if "=" not in entry:
            raise ValidationError("extra-param must use key=value format.")
        key, value = entry.split("=", 1)
        extra_params[key] = value
    return service.create_fslike_dataset(
        name=args.name,
        dataset_type=args.type,
        connection=args.connection,
        path_in_connection=args.path_in_connection,
        extra_params=extra_params,
        dry_run=not args.apply,
    )


def _handle_dataset_create_sql_table(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.create_sql_table_dataset(
        name=args.name,
        dataset_type=args.type,
        connection=args.connection,
        table=args.table,
        schema=args.schema,
        catalog=args.catalog,
        dry_run=not args.apply,
    )


def _handle_dataset_create_s3(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.create_s3_dataset(
        name=args.name,
        connection=args.connection,
        path_in_connection=args.path_in_connection,
        bucket=args.bucket,
        dry_run=not args.apply,
    )


def _handle_dataset_create_gcs(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.create_gcs_dataset(
        name=args.name,
        connection=args.connection,
        path_in_connection=args.path_in_connection,
        bucket=args.bucket,
        dry_run=not args.apply,
    )


def _handle_dataset_create_azure_blob(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.create_azure_blob_dataset(
        name=args.name,
        connection=args.connection,
        path_in_connection=args.path_in_connection,
        container=args.container,
        dry_run=not args.apply,
    )


def _handle_dataset_definition_get(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.get_definition(args.dataset)


def _handle_dataset_definition_set(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    definition = _resolve_json_input(args, "definition")
    return service.set_definition(args.dataset, definition, dry_run=not args.apply)


def _handle_dataset_copy_to(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.copy_to(
        args.dataset,
        args.target,
        sync_schema=not args.no_sync_schema,
        write_mode=args.write_mode,
        dry_run=not args.apply,
    )


def _handle_dataset_clear(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    partitions = None
    if args.partitions:
        partitions = [part.strip() for part in args.partitions.split(",") if part.strip()]
    return service.clear(args.dataset, partitions=partitions, dry_run=not args.apply)


def _handle_dataset_upload_file(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    file_path = Path(args.file)
    with file_path.open("rb") as stream:
        return service.uploaded_add_file(
            args.dataset,
            fp=stream,
            filename=args.filename,
            dry_run=not args.apply,
        )


def _handle_dataset_build(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    partitions = None
    if args.partitions:
        partitions = [part.strip() for part in args.partitions.split(",") if part.strip()]
    return service.build(
        args.dataset,
        job_type=args.job_type,
        partitions=partitions,
        wait=not args.no_wait,
        no_fail=args.no_fail,
        dry_run=not args.apply,
    )


def _handle_dataset_delete(args: argparse.Namespace) -> dict[str, Any]:
    service = DatasetsService(_load_project(args))
    return service.delete(args.dataset, drop_data=args.drop_data, dry_run=not args.apply)


def _handle_recipe_list(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.list(as_type=args.as_type)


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
    partitions = None
    if args.partitions:
        partitions = [part.strip() for part in args.partitions.split(",") if part.strip()]
    return service.run(
        args.recipe,
        job_type=args.job_type,
        partitions=partitions,
        wait=not args.no_wait,
        no_fail=args.no_fail,
        dry_run=not args.apply,
    )


def _handle_recipe_delete(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.delete(args.recipe, dry_run=not args.apply)


def _handle_recipe_settings_get(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.get_settings(args.recipe)


def _handle_recipe_settings_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    patch = _resolve_json_input(args, "settings")
    if patch is None:
        raise ValueError("settings patch is required.")
    return service.patch_settings(args.recipe, patch, dry_run=not args.apply)


def _handle_recipe_has_input(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return {
        "project_key": service.project.project_key,
        "recipe_name": args.recipe,
        "input": args.input,
        "has_input": service.has_input(args.recipe, args.input),
    }


def _handle_recipe_replace_input(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.replace_input(
        args.recipe,
        old_input=args.old_input,
        new_input=args.new_input,
        dry_run=not args.apply,
    )


def _handle_recipe_set_code_env(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.set_code_env(
        args.recipe,
        inherit=args.inherit,
        code_env=args.code_env,
        use_builtin=args.use_builtin,
        dry_run=not args.apply,
    )


def _handle_recipe_schema_updates(args: argparse.Namespace) -> dict[str, Any]:
    service = RecipesService(_load_project(args))
    return service.schema_updates(args.recipe, apply_updates=args.apply, dry_run=not args.apply)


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
    return service.run_and_wait(
        scenario_id,
        params=params,
        no_fail=args.no_fail,
        dry_run=not args.apply,
    )


def _handle_scenario_list(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.list(as_type=args.as_type)


def _handle_scenario_get(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.get(args.scenario)


def _handle_scenario_status(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.status(args.scenario)


def _handle_scenario_settings(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.settings(args.scenario)


def _handle_scenario_run(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    params = _resolve_json_input(args, "params", required=False)
    return service.run(args.scenario, params=params, dry_run=not args.apply)


def _handle_scenario_last_runs(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.last_runs(
        args.scenario,
        limit=args.limit,
        only_finished_runs=args.only_finished_runs,
    )


def _handle_scenario_last_finished(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.last_finished_run(args.scenario)


def _handle_scenario_last_successful(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.last_successful_run(args.scenario)


def _handle_scenario_current_run(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.current_run(args.scenario)


def _handle_scenario_get_run(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.get_run(args.scenario, args.run_id)


def _handle_scenario_average_duration(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.average_duration(args.scenario, limit=args.limit)


def _handle_scenario_create(args: argparse.Namespace) -> dict[str, Any]:
    service = ScenariosService(_load_project(args))
    return service.create(
        args.name,
        args.type,
        definition=_resolve_json_input(args, "definition", required=False),
        dry_run=not args.apply,
    )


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


def _handle_webapp_request(args: argparse.Namespace) -> dict[str, Any]:
    service = WebappsService(_load_project(args))
    config = load_config(args.config)
    timeout = args.timeout or config.defaults.webapp_smoke_timeout_seconds
    payload = _resolve_json_input(args, "payload")
    return service.call_backend(
        args.webapp,
        path=args.path,
        method=args.method,
        payload=payload,
        timeout_seconds=timeout,
        dry_run=not args.apply,
    )


def _handle_deployment_list(args: argparse.Namespace) -> dict[str, Any]:
    service = DeploymentsService(_load_project(args))
    return service.list_applications()


def _handle_deployment_get(args: argparse.Namespace) -> dict[str, Any]:
    service = DeploymentsService(_load_project(args))
    return service.get(args.application)


def _handle_deployment_set_status(args: argparse.Namespace) -> dict[str, Any]:
    service = DeploymentsService(_load_project(args))
    return service.set_status(args.application, args.status, dry_run=not args.apply)


def _handle_dashboard_list(args: argparse.Namespace) -> dict[str, Any]:
    service = DashboardsService(_load_project(args))
    return service.list()


def _handle_dashboard_get(args: argparse.Namespace) -> dict[str, Any]:
    service = DashboardsService(_load_project(args))
    return service.get(args.dashboard)


def _handle_dashboard_set_tags(args: argparse.Namespace) -> dict[str, Any]:
    service = DashboardsService(_load_project(args))
    tags = _resolve_json_input(args, "tags", expect_list=True)
    return service.set_tags(args.dashboard, tags, dry_run=not args.apply)


def _handle_permissions_list(args: argparse.Namespace) -> dict[str, Any]:
    service = PermissionsService(_load_project(args))
    return service.list()


def _handle_permissions_get(args: argparse.Namespace) -> dict[str, Any]:
    service = PermissionsService(_load_project(args))
    return service.get(args.permission)


def _handle_permissions_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = PermissionsService(_load_project(args))
    patch_data = _resolve_json_input(args, "patch")
    return service.patch(args.permission, patch_data, dry_run=not args.apply)


def _handle_agent_list(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.list()


def _handle_agent_list_llms(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.list_llms(
        purpose=args.purpose,
        only_agent_ids=args.only_agent_ids,
    )


def _handle_agent_list_versions(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.list_versions(args.agent)


def _handle_agent_get_version_settings(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.get_version_settings(
        args.agent,
        version_id=args.version_id,
    )


def _handle_agent_set_version_llm(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.set_version_llm(
        args.agent,
        args.llm_id,
        version_id=args.version_id,
        dry_run=not args.apply,
    )


def _handle_agent_add_tool_to_version(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.add_tool_to_version(
        args.agent,
        args.tool_id,
        version_id=args.version_id,
        dry_run=not args.apply,
    )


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
    return service.query(
        args.agent,
        message=args.message,
        system_message=args.system_message,
        memory_fragment=_resolve_json_input(args, "memory-fragment", required=False),
        tool_calls=_resolve_json_input(args, "tool-calls", required=False, expect_list=True),
        tool_validation_requests=_resolve_json_input(args, "tool-validation-request", required=False),
        tool_validation_responses=_resolve_json_input(args, "tool-validation-response", required=False),
    )


def _handle_agent_status(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.status(args.agent, version_id=args.version_id)


def _handle_agent_wake_up(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.wake_up(args.agent, version_id=args.version_id, dry_run=not args.apply)


def _handle_agent_shutdown(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.shutdown(
        args.agent,
        version_id=args.version_id,
        force=args.force,
        dry_run=not args.apply,
    )


def _handle_agent_delete(args: argparse.Namespace) -> dict[str, Any]:
    service = AgentsService(_load_project(args))
    return service.delete(args.agent, dry_run=not args.apply)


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
    return service.run(
        args.tool,
        input_text=args.input,
        context=context,
        subtool_name=args.subtool_name,
        memory_fragment=_resolve_json_input(args, "memory-fragment", required=False),
        tool_validation_requests=_resolve_json_input(args, "tool-validation-request", required=False, expect_list=True),
        tool_validation_responses=_resolve_json_input(args, "tool-validation-response", required=False, expect_list=True),
    )


def _handle_tool_delete(args: argparse.Namespace) -> dict[str, Any]:
    service = ToolsService(_load_project(args))
    return service.delete(args.tool, dry_run=not args.apply)


def _handle_tool_describe(args: argparse.Namespace) -> dict[str, Any]:
    service = ToolsService(_load_project(args))
    context = _resolve_json_input(args, "context")
    descriptor = _resolve_json_input(args, "descriptor")
    if descriptor is None:
        raise ValidationError("descriptor input is required for tool describe.")
    return service.describe_tool_call(
        args.tool,
        input_text=args.input,
        descriptor=descriptor,
        context=context,
        subtool_name=args.subtool_name,
    )


def _handle_plugin_list(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.list()


def _handle_plugin_get(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.get(args.plugin_id)


def _handle_plugin_delete(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.delete(args.plugin_id, force=args.force, dry_run=not args.apply)


def _handle_plugin_install_store(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.install_from_store(
        plugin_id=args.plugin_id,
        wait=args.wait,
        dry_run=not args.apply,
    )


def _handle_plugin_install_git(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.install_from_git(
        repository_url=args.repository_url,
        checkout=args.checkout,
        subpath=args.subpath,
        wait=args.wait,
        dry_run=not args.apply,
    )


def _handle_plugin_install_archive(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    with open(args.archive_file, "rb") as stream:
        return service.install_from_archive(
            fp=stream,
            wait=args.wait,
            dry_run=not args.apply,
        )


def _handle_plugin_settings_get(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.get_settings(args.plugin_id)


def _handle_plugin_settings_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    patch_data = _resolve_json_input(args, "patch")
    return service.patch_settings(args.plugin_id, patch_data, dry_run=not args.apply)


def _handle_plugin_project_settings_get(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.get_project_settings(args.plugin_id, project_key=args.project_key)


def _handle_plugin_project_settings_patch(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    patch_data = _resolve_json_input(args, "patch")
    return service.patch_project_settings(
        args.plugin_id,
        patch_data,
        project_key=args.project_key,
        dry_run=not args.apply,
    )


def _handle_plugin_usages(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.list_usages(args.plugin_id, project_key=args.project)


def _handle_plugin_files_list(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.list_files(args.plugin_id)


def _handle_plugin_files_get(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.get_file(args.plugin_id, path=args.path)


def _handle_plugin_files_put(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    content = _resolve_text_input(args, "content")
    with ExitStack() as stack:
        if args.content_file:
            file_stream = stack.enter_context(open(args.content_file, "r", encoding="utf-8"))
            return service.put_file(
                args.plugin_id,
                path=args.path,
                fp=file_stream,
                dry_run=not args.apply,
            )

        content_stream = StringIO(content)
        return service.put_file(
            args.plugin_id,
            path=args.path,
            fp=content_stream,
            dry_run=not args.apply,
        )


def _handle_plugin_files_rename(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.rename_file(args.plugin_id, path=args.path, new_name=args.new_name, dry_run=not args.apply)


def _handle_plugin_files_move(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.move_file(
        args.plugin_id,
        path=args.path,
        new_path=args.new_path,
        dry_run=not args.apply,
    )


def _handle_plugin_set_code_env(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.set_code_env(args.plugin_id, args.code_env, dry_run=not args.apply)


def _handle_plugin_create_code_env(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.create_code_env(
        args.plugin_id,
        python_interpreter=args.python_interpreter,
        conda=args.conda,
        wait=args.wait,
        dry_run=not args.apply,
    )


def _handle_plugin_update_code_env(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.update_code_env(args.plugin_id, wait=args.wait, dry_run=not args.apply)


def _handle_plugin_update_from_store(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.update_from_store(args.plugin_id, wait=args.wait, dry_run=not args.apply)


def _handle_plugin_update_from_git(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    return service.update_from_git(
        args.plugin_id,
        repository_url=args.repository_url,
        checkout=args.checkout,
        subpath=args.subpath,
        wait=args.wait,
        dry_run=not args.apply,
    )


def _handle_plugin_update_from_zip(args: argparse.Namespace) -> dict[str, Any]:
    service = PluginsService(_load_client(args))
    with open(args.archive_file, "rb") as stream:
        return service.update_from_zip(
            args.plugin_id,
            fp=stream,
            wait=args.wait,
            dry_run=not args.apply,
        )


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
    parser.set_defaults(mutating=True, requires_apply=False)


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
    expect_list: bool = False,
) -> None:
    parser.add_argument(f"--{name}-json", help=f"Inline JSON for {name}.")
    parser.add_argument(f"--{name}-file", help=f"Read JSON for {name} from a local file.")
    required_key = f"{name.replace('-', '_')}_required"
    parser.set_defaults(**{required_key: required})


def _resolve_text_input(args: argparse.Namespace, name: str) -> str:
    inline_value = getattr(args, name)
    file_value = getattr(args, f"{name}_file")
    if bool(inline_value) == bool(file_value):
        raise ValidationError(f"Provide exactly one of --{name} or --{name}-file.")
    if inline_value:
        return inline_value
    return Path(file_value).read_text(encoding="utf-8")


def _resolve_json_input(
    args: argparse.Namespace,
    name: str,
    *,
    required: bool = True,
    expect_list: bool = False,
    allow_any: bool = False,
) -> Any | None:
    normalized_name = name.replace("-", "_")
    inline_value = getattr(args, f"{normalized_name}_json", None)
    file_value = getattr(args, f"{normalized_name}_file", None)
    required = getattr(args, f"{normalized_name}_required", required)
    if not inline_value and not file_value:
        if required:
            raise ValidationError(f"Provide one of --{name}-json or --{name}-file.")
        return None
    if inline_value and file_value:
        raise ValidationError(f"Provide only one of --{name}-json or --{name}-file.")
    payload = inline_value or Path(file_value).read_text(encoding="utf-8")
    value = json.loads(payload)
    if expect_list and not isinstance(value, list):
        raise ValidationError(f"{name} input must decode to a JSON array.")
    if not allow_any and not isinstance(value, (dict, list)):
        raise ValidationError(f"{name} input must decode to a JSON object.")
    return value


def _build_command_path(args: argparse.Namespace) -> str:
    """Build a human-readable command path for reporting."""
    parts = []
    if getattr(args, "command", None):
        parts.append(str(args.command))
    command_segments = [
        "projects_command",
        "flow_command",
        "managed_folder_command",
        "connections_command",
        "jobs_command",
        "library_command",
        "dataset_command",
        "recipe_command",
        "scenario_command",
        "webapp_command",
        "deployment_command",
        "dashboard_command",
        "permissions_command",
        "agent_command",
        "tool_command",
        "plugin_command",
        "plugin_settings_command",
        "plugin_project_settings_command",
        "plugin_files_command",
        "plugin_code_env_command",
        "plugin_update_command",
    ]
    for segment in command_segments:
        value = getattr(args, segment, None)
        if value:
            parts.append(str(value))
    return " ".join(parts)


def _render_error(
    exc: BaseException,
    command: str | None = None,
    *,
    include_context: bool = False,
) -> dict[str, Any]:
    """Return a structured error payload with clearer operator guidance."""
    command_name = command or "unknown"
    payload: dict[str, Any] = {
        "command": command_name,
        "type": exc.__class__.__name__,
        "message": str(exc),
        "severity": "error",
        "resolution": None,
        "hint": None,
        "actions": [],
    }
    if isinstance(exc, ConfigError):
        payload["hint"] = (
            "Check config path and required values in config/dss.toml; copy from "
            "config/dss.toml.example and set host/api_key/project_key."
        )
        payload["resolution"] = "resolve_dss_target"
        payload["actions"] = [
            "Verify the path passed to --config.",
            "Validate required env overrides when not using the config file.",
            "Retry with `dku-skill ping`.",
        ]
    elif isinstance(exc, ValidationError):
        payload["hint"] = (
            "Input validation failed before any DSS mutation. Check required flags, "
            "project scope, and object identifiers."
        )
        payload["resolution"] = "validate_inputs"
        payload["actions"] = [
            "Re-run the command with --help.",
            "Use the matching read command first to confirm current object names.",
        ]
    elif isinstance(exc, DSSOperationError):
        payload["hint"] = (
            "The DSS API call path is not supported by this client or instance for that asset."
        )
        payload["resolution"] = "verify_api_capability"
        payload["actions"] = [
            "Confirm the object type and Dataiku version support.",
            "Re-run with --dry-run and a read/get command for comparison.",
        ]
    elif isinstance(exc, FileNotFoundError):
        payload["hint"] = "Verify the referenced file path is correct and readable."
        payload["resolution"] = "fix_file_inputs"
        payload["actions"] = [
            "Check --*-file path values and working directory.",
            "Retry with a fully qualified file path.",
        ]
    elif isinstance(exc, json.JSONDecodeError):
        payload["hint"] = "JSON payload could not be decoded. Check punctuation, quoting, and structure."
        payload["resolution"] = "fix_json_payload"
        payload["actions"] = [
            "Validate JSON with a formatter before re-running.",
            "Use --*-json for short payloads and --*-file for larger payloads.",
        ]
    elif isinstance(exc, ValueError):
        payload["hint"] = "Check command flags and parameter format in the CLI docs."
        payload["resolution"] = "fix_command_input"
        payload["actions"] = [
            "Run in dry-run mode first.",
            "Retry with explicit enum values and valid IDs.",
        ]
    elif include_context:
        payload["severity"] = "warning"
        payload["hint"] = "Unexpected runtime error. Re-run with context and inspect logs."
        payload["resolution"] = "rerun_with_context"
        payload["actions"] = [
            "Retry with explicit --project and the smallest non-mutating command first.",
            "Verify auth/host connectivity and DSS API limits.",
            "Capture client exception details for the failing endpoint.",
        ]
    return payload


def _enrich_mutation_result(
    result: dict[str, Any],
    args: argparse.Namespace,
    command_path: str,
) -> dict[str, Any]:
    """Attach stable CLI metadata and rollback guidance for mutating commands."""
    dry_run_mode = not getattr(args, "apply", False)
    applied = bool(result.get("applied", False))
    changed = bool(result.get("changed", False))
    if "changed" not in result:
        if dry_run_mode:
            changed = isinstance(result.get("diff"), str) and bool(result.get("diff").strip())
        else:
            changed = applied or True
    result["operation_mode"] = "apply" if not dry_run_mode else "dry-run"
    result["dry_run"] = bool(dry_run_mode or result.get("dry_run", False))
    result["command"] = command_path
    result["mutating"] = True
    result["changed"] = bool(changed)
    if dry_run_mode:
        result.setdefault(
            "next_step",
            "Dry-run preview only. Re-run with --apply to execute mutation.",
        )
        if result.get("diff") and not isinstance(result["diff"], str):
            result["diff"] = str(result["diff"])
        if changed:
            result["rollback"] = {
                "status": "not_executed",
                "message": (
                    "No remote change applied. Capture pre-change state with the "
                    "matching read/get command, then re-apply."
                ),
            }
        else:
            result["rollback"] = {
                "status": "noop",
                "message": "No diff detected; no remote changes were applied.",
            }
        return result

    if changed:
        result.setdefault(
            "rollback",
            _default_rollback_guidance(args, result, changed=True),
        )
        result.setdefault(
            "next_step",
            "Run the appropriate verification command and capture run artifacts.",
        )
    else:
        result["rollback"] = {
            "status": "noop",
            "message": "No diff detected; no remote changes were applied.",
        }
        result["next_step"] = "No-op. Confirm inputs and retry from a read/get-backed payload."
    return result


def _default_rollback_guidance(
    args: argparse.Namespace,
    result: dict[str, Any],
    *,
    changed: bool,
) -> dict[str, Any]:
    resource = _infer_resource_label(args, result)
    return {
        "status": "recommended",
        "resource": resource,
        "message": (
            "Capture before-state via the matching read/get command first, then re-apply "
            "an inverse patch/ payload. Keep pre-change payload in git or a local backup."
        ),
    }


def _infer_resource_label(args: argparse.Namespace, result: dict[str, Any]) -> str:
    """Extract a concise label for mutation target object."""
    if getattr(args, "project", None):
        project = f"project={args.project}"
    else:
        project = f"project={result.get('project_key')}" if result.get("project_key") else None
    for key in (
        "webapp",
        "scenario",
        "recipe",
        "agent",
        "tool",
        "dataset",
        "path",
        "folder_path",
        "project_key",
        "name",
    ):
        value = getattr(args, key, None)
        if value:
            return f"{key}={value}"
    if project:
        return project
    return "unknown"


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
