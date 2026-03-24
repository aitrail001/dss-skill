from __future__ import annotations

from pathlib import Path
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from dku_skill.config import load_config
from dku_skill.errors import ConfigError


class ConfigTests(unittest.TestCase):
    def test_loads_file_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "dss.toml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    [dss]
                    host = "https://example.invalid"
                    api_key = "token-1"

                    [defaults]
                    project_key = "DSS_DEV"
                    webapp_smoke_timeout_seconds = 45
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )
            config = load_config(config_path, env={})
        self.assertEqual(config.dss.host, "https://example.invalid")
        self.assertEqual(config.dss.api_key, "token-1")
        self.assertEqual(config.defaults.project_key, "DSS_DEV")
        self.assertEqual(config.defaults.webapp_smoke_timeout_seconds, 45)

    def test_env_overrides_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "dss.toml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    [dss]
                    host = "https://file.invalid"
                    api_key = "file-token"
                    insecure_tls = false
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )
            config = load_config(
                config_path,
                env={
                    "DKU_DSS_HOST": "https://env.invalid",
                    "DKU_DSS_API_KEY": "env-token",
                    "DKU_DSS_INSECURE_TLS": "true",
                },
            )
        self.assertEqual(config.dss.host, "https://env.invalid")
        self.assertEqual(config.dss.api_key, "env-token")
        self.assertTrue(config.dss.insecure_tls)

    def test_missing_config_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.toml"
            with self.assertRaises(ConfigError):
                load_config(path, env={"DKU_DSS_FALLBACK_TO_HOME_CONFIG": "false"})

    def test_home_fallback_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home_config = Path(tmp) / ".config.json"
            home_config.write_text(
                '{"host": "https://home.invalid", "api_key": "home-token"}',
                encoding="utf-8",
            )
            with patch("dku_skill.config.HOME_CONFIG_PATH", home_config):
                config = load_config(Path(tmp) / "missing.toml", env={})
        self.assertEqual(config.dss.host, "https://home.invalid")
        self.assertEqual(config.dss.api_key, "home-token")
        self.assertTrue(config.used_home_fallback)

