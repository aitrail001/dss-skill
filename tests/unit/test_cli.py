from __future__ import annotations

import unittest

from dku_skill.cli import _build_command_path, build_parser


class CliParserTests(unittest.TestCase):
    def test_projects_subcommands_parse(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            ["projects", "get", "--project-key", "DSS_DEV"]
        )
        self.assertEqual(args.projects_command, "get")
        self.assertEqual(args.project_key, "DSS_DEV")

        args = parser.parse_args(
            [
                "projects",
                "settings",
                "patch",
                "--project-key",
                "DSS_DEV",
                "--settings-json",
                "{\"description\":\"x\"}",
            ]
        )
        self.assertEqual(args.projects_settings_command, "patch")
        self.assertFalse(args.apply)

        args = parser.parse_args(
            ["projects", "rename", "--project-key", "DSS_DEV", "--new-name", "New Name"]
        )
        self.assertEqual(args.projects_command, "rename")

    def test_agent_create_allows_plugin_agent_type(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "agent",
                "create",
                "--project",
                "DSS_DEV",
                "--name",
                "plugin_agent",
                "--type",
                "PLUGIN_AGENT",
                "--plugin-agent-type",
                "plugin_type",
            ]
        )
        self.assertEqual(args.name, "plugin_agent")
        self.assertEqual(args.type, "PLUGIN_AGENT")
        self.assertEqual(args.plugin_agent_type, "plugin_type")

    def test_flow_managed_folder_jobs_and_connections_parse(self) -> None:
        parser = build_parser()

        flow_args = parser.parse_args(
            ["flow", "list-dataset-links", "--project", "DSS_DEV", "--dataset", "dataset_1"]
        )
        self.assertEqual(flow_args.flow_command, "list-dataset-links")
        self.assertEqual(flow_args.dataset, "dataset_1")

        folder_args = parser.parse_args(
            [
                "managed-folder",
                "patch",
                "--project",
                "DSS_DEV",
                "--path",
                "/mf/raw",
                "--patch-json",
                '{"description":"ci"}',
            ]
        )
        self.assertEqual(folder_args.managed_folder_command, "patch")
        self.assertEqual(folder_args.path, "/mf/raw")

        conn_args = parser.parse_args(["connections", "get", "--name", "conn_filesystem"])
        self.assertEqual(conn_args.connections_command, "get")
        self.assertEqual(conn_args.name, "conn_filesystem")

        jobs_args = parser.parse_args(["jobs", "run", "--recipe", "recipe_1", "--project", "DSS_DEV"])
        self.assertEqual(jobs_args.jobs_command, "run")
        self.assertFalse(jobs_args.apply)

    def test_run_commands_include_apply_flag(self) -> None:
        parser = build_parser()

        recipe_run = parser.parse_args(
            ["recipe", "run", "--project", "DSS_DEV", "--recipe", "recipe_1", "--no-wait"]
        )
        self.assertEqual(recipe_run.recipe_command, "run")
        self.assertFalse(recipe_run.apply)

        scenario_run = parser.parse_args(
            ["scenario", "run", "--project", "DSS_DEV", "--scenario", "scenario_1"]
        )
        self.assertEqual(scenario_run.scenario_command, "run")
        self.assertFalse(scenario_run.apply)

        scenario_run_wait = parser.parse_args(
            ["scenario", "run-and-wait", "--project", "DSS_DEV", "--scenario", "scenario_1"]
        )
        self.assertEqual(scenario_run_wait.scenario_command, "run-and-wait")
        self.assertFalse(scenario_run_wait.apply)

    def test_plugin_parser_paths_and_apply_flags(self) -> None:
        parser = build_parser()

        plugin_list = parser.parse_args(["plugin", "list"])
        self.assertEqual(plugin_list.plugin_command, "list")
        self.assertEqual(_build_command_path(plugin_list), "plugin list")

        plugin_install = parser.parse_args(
            ["plugin", "install-store", "--plugin-id", "my-plugin"]
        )
        self.assertEqual(plugin_install.plugin_command, "install-store")
        self.assertFalse(plugin_install.apply)

        plugin_get = parser.parse_args(["plugin", "get", "--plugin-id", "my-plugin"])
        self.assertEqual(plugin_get.plugin_command, "get")

        plugin_files_put = parser.parse_args(
            [
                "plugin",
                "files",
                "put",
                "--plugin-id",
                "my-plugin",
                "--path",
                "/plugin.py",
                "--content",
                "print('hello')",
            ]
        )
        self.assertEqual(plugin_files_put.plugin_command, "files")
        self.assertEqual(plugin_files_put.plugin_files_command, "put")
        self.assertEqual(plugin_files_put.path, "/plugin.py")
        self.assertTrue(plugin_files_put.content == "print('hello')")

        plugin_code_env_set = parser.parse_args(
            [
                "plugin",
                "code-env",
                "set",
                "--plugin-id",
                "my-plugin",
                "--code-env",
                "python-3.11",
            ]
        )
        self.assertEqual(plugin_code_env_set.plugin_command, "code-env")
        self.assertEqual(plugin_code_env_set.plugin_code_env_command, "set")
        self.assertFalse(plugin_code_env_set.apply)

        plugin_update_zip = parser.parse_args(
            [
                "plugin",
                "update",
                "zip",
                "--plugin-id",
                "my-plugin",
                "--archive-file",
                "/tmp/plugin.zip",
            ]
        )
        self.assertEqual(plugin_update_zip.plugin_command, "update")
        self.assertEqual(plugin_update_zip.plugin_update_command, "zip")

    def test_deployment_dashboard_permissions_parse(self) -> None:
        parser = build_parser()

        deployment_list = parser.parse_args(["deployment", "list", "--project", "DSS_DEV"])
        self.assertEqual(deployment_list.deployment_command, "list")
        self.assertEqual(deployment_list.project, "DSS_DEV")

        deployment_get = parser.parse_args(
            ["deployment", "get", "--project", "DSS_DEV", "--application", "app_1"]
        )
        self.assertEqual(deployment_get.application, "app_1")

        deployment_set = parser.parse_args(
            [
                "deployment",
                "set-status",
                "--project",
                "DSS_DEV",
                "--application",
                "app_1",
                "--status",
                "RUNNING",
            ]
        )
        self.assertEqual(deployment_set.status, "RUNNING")
        self.assertFalse(deployment_set.apply)

        dashboard_list = parser.parse_args(["dashboard", "list", "--project", "DSS_DEV"])
        self.assertEqual(dashboard_list.dashboard_command, "list")
        dashboard_get = parser.parse_args(
            ["dashboard", "get", "--project", "DSS_DEV", "--dashboard", "dash_1"]
        )
        self.assertEqual(dashboard_get.dashboard, "dash_1")

        dashboard_set = parser.parse_args(
            [
                "dashboard",
                "set-tags",
                "--project",
                "DSS_DEV",
                "--dashboard",
                "dash_1",
                "--tags-json",
                '["ops", "ci"]',
            ]
        )
        self.assertEqual(dashboard_set.dashboard, "dash_1")
        self.assertEqual(parser.parse_args(["permissions", "list", "--project", "DSS_DEV"]).permissions_command, "list")

        permissions_get = parser.parse_args(
            ["permissions", "get", "--project", "DSS_DEV", "--permission", "perm_1"]
        )
        self.assertEqual(permissions_get.permission, "perm_1")

        permissions_patch = parser.parse_args(
            [
                "permissions",
                "patch",
                "--project",
                "DSS_DEV",
                "--permission",
                "perm_1",
                "--patch-json",
                '{"role":"viewer"}',
            ]
        )
        self.assertEqual(permissions_patch.permission, "perm_1")
        self.assertFalse(permissions_patch.apply)
