"""Typed configuration and response models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .errors import ConfigError


@dataclass(frozen=True)
class DSSConnectionConfig:
    """Connection details for a DSS instance."""

    host: str
    api_key: str
    insecure_tls: bool = False
    client_certificate: str | None = None
    fallback_to_home_config: bool = True
    home_config_profile: str | None = None

    def __post_init__(self) -> None:
        if not self.host.strip():
            raise ConfigError("DSS host is required.")
        if not self.api_key.strip():
            raise ConfigError("DSS api_key is required.")


@dataclass(frozen=True)
class DSSDefaultsConfig:
    """Repo-local defaults for DSS operations."""

    project_key: str | None = None
    scenario_id: str | None = None
    webapp_smoke_path: str = "/"
    webapp_smoke_timeout_seconds: int = 30

    def __post_init__(self) -> None:
        if self.webapp_smoke_timeout_seconds <= 0:
            raise ConfigError("defaults.webapp_smoke_timeout_seconds must be positive.")


@dataclass(frozen=True)
class DSSConfig:
    """Resolved runtime config."""

    dss: DSSConnectionConfig
    defaults: DSSDefaultsConfig
    source_path: Path | None = None
    used_home_fallback: bool = False

    def require_project_key(self, override: str | None = None) -> str:
        """Return an explicit project key or raise a helpful error."""
        project_key = override or self.defaults.project_key
        if not project_key:
            raise ConfigError(
                "A DSS project key is required. Pass --project or set defaults.project_key."
            )
        return project_key

