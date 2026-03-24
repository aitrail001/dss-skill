"""Construct DSS clients in one place."""

from __future__ import annotations

from typing import Any

from .errors import ConfigError
from .models import DSSConfig


def get_client(config: DSSConfig) -> Any:
    """Create a configured `DSSClient` instance."""
    try:
        from dataikuapi import DSSClient
    except ImportError as exc:  # pragma: no cover
        raise ConfigError(
            "dataiku-api-client is not installed. Install dependencies before using dku-skill."
        ) from exc

    kwargs: dict[str, Any] = {
        "host": config.dss.host,
        "api_key": config.dss.api_key,
        "no_check_certificate": config.dss.insecure_tls,
    }
    if config.dss.client_certificate:
        kwargs["client_certificate"] = config.dss.client_certificate
    return DSSClient(**kwargs)

