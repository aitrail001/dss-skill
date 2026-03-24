"""Load DSS config from repo files, env vars, and an optional home fallback."""

from __future__ import annotations

from pathlib import Path
import json
import os
from typing import Any, Mapping

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

from .errors import ConfigError
from .models import DSSConfig, DSSConnectionConfig, DSSDefaultsConfig
from .patching import deep_merge


DEFAULT_CONFIG_PATH = Path("config/dss.toml")
HOME_CONFIG_PATH = Path("~/.dataiku/.config.json").expanduser()

ENV_ALIASES: dict[str, tuple[str, ...]] = {
    "dss.host": ("DKU_DSS_HOST", "DSS_HOST", "DATAIKU_DSS_URL"),
    "dss.api_key": ("DKU_DSS_API_KEY", "DSS_API_KEY", "DATAIKU_DSS_API_KEY"),
    "dss.insecure_tls": ("DKU_DSS_INSECURE_TLS", "DSS_INSECURE_TLS"),
    "dss.client_certificate": ("DKU_DSS_CLIENT_CERTIFICATE", "DSS_CLIENT_CERTIFICATE"),
    "dss.home_config_profile": ("DKU_DSS_HOME_PROFILE",),
    "dss.fallback_to_home_config": ("DKU_DSS_FALLBACK_TO_HOME_CONFIG",),
    "defaults.project_key": ("DKU_DSS_PROJECT_KEY", "DSS_PROJECT_KEY"),
    "defaults.scenario_id": ("DKU_DSS_SCENARIO_ID", "DSS_SCENARIO_ID"),
    "defaults.webapp_smoke_path": ("DKU_DSS_WEBAPP_SMOKE_PATH",),
    "defaults.webapp_smoke_timeout_seconds": ("DKU_DSS_WEBAPP_SMOKE_TIMEOUT_SECONDS",),
}


def load_config(
    config_path: str | Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
) -> DSSConfig:
    """Resolve config from repo file, env overrides, and optional home fallback."""
    env_mapping = dict(os.environ if env is None else env)
    path = Path(config_path or env_mapping.get("DKU_DSS_CONFIG", DEFAULT_CONFIG_PATH))
    file_data = _load_toml_file(path) if path.exists() else {}

    fallback_allowed = _bool_or_default(
        _first_env(env_mapping, ENV_ALIASES["dss.fallback_to_home_config"])
        if _first_env(env_mapping, ENV_ALIASES["dss.fallback_to_home_config"]) is not None
        else _read_nested(file_data, "dss", "fallback_to_home_config"),
        default=True,
    )
    home_profile = _first_env(
        env_mapping, ENV_ALIASES["dss.home_config_profile"]
    ) or _read_nested(file_data, "dss", "home_config_profile")

    home_data: dict[str, Any] = {}
    used_home_fallback = False
    if fallback_allowed:
        home_data = _load_home_config(profile=home_profile)
        used_home_fallback = bool(home_data)

    env_data = _env_overrides(env_mapping)
    merged = deep_merge(home_data, file_data)
    merged = deep_merge(merged, env_data)

    try:
        dss_section = merged["dss"]
    except KeyError as exc:  # pragma: no cover - exercised via ConfigError path
        raise ConfigError(
            f"Could not resolve DSS config from {path} or {HOME_CONFIG_PATH}."
        ) from exc

    defaults_section = merged.get("defaults", {})
    return DSSConfig(
        dss=DSSConnectionConfig(
            host=str(dss_section.get("host", "")).strip(),
            api_key=str(dss_section.get("api_key", "")).strip(),
            insecure_tls=_bool_or_default(dss_section.get("insecure_tls"), default=False),
            client_certificate=_none_if_blank(dss_section.get("client_certificate")),
            fallback_to_home_config=_bool_or_default(
                dss_section.get("fallback_to_home_config"), default=True
            ),
            home_config_profile=_none_if_blank(dss_section.get("home_config_profile")),
        ),
        defaults=DSSDefaultsConfig(
            project_key=_none_if_blank(defaults_section.get("project_key")),
            scenario_id=_none_if_blank(defaults_section.get("scenario_id")),
            webapp_smoke_path=str(defaults_section.get("webapp_smoke_path", "/")),
            webapp_smoke_timeout_seconds=int(
                defaults_section.get("webapp_smoke_timeout_seconds", 30)
            ),
        ),
        source_path=path if path.exists() else None,
        used_home_fallback=used_home_fallback,
    )


def _load_toml_file(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def _load_home_config(*, profile: str | None) -> dict[str, Any]:
    """Best-effort fallback for a local Dataiku config file."""
    if not HOME_CONFIG_PATH.exists():
        return {}
    with HOME_CONFIG_PATH.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    candidates = [raw]
    for key in ("instances", "dss_instances", "profiles"):
        nested = raw.get(key)
        if isinstance(nested, dict):
            if profile and isinstance(nested.get(profile), dict):
                candidates.insert(0, nested[profile])
            if "default" in nested and isinstance(nested["default"], dict):
                candidates.append(nested["default"])

    for candidate in candidates:
        host = _first_present(candidate, "host", "url", "base_url")
        api_key = _first_present(candidate, "api_key", "apiKey", "apikey")
        insecure_tls = _first_present(candidate, "insecure_tls", "no_check_certificate")
        client_certificate = _first_present(candidate, "client_certificate", "clientCertificate")
        if host and api_key:
            return {
                "dss": {
                    "host": host,
                    "api_key": api_key,
                    "insecure_tls": bool(insecure_tls) if insecure_tls is not None else False,
                    "client_certificate": client_certificate,
                }
            }
    return {}


def _env_overrides(env: Mapping[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for dotted_key, aliases in ENV_ALIASES.items():
        value = _first_env(env, aliases)
        if value is None:
            continue
        _assign_nested(result, dotted_key.split("."), _coerce_env_value(dotted_key, value))
    return result


def _assign_nested(target: dict[str, Any], keys: list[str], value: Any) -> None:
    cursor = target
    for key in keys[:-1]:
        cursor = cursor.setdefault(key, {})
    cursor[keys[-1]] = value


def _read_nested(mapping: Mapping[str, Any], *keys: str) -> Any:
    cursor: Any = mapping
    for key in keys:
        if not isinstance(cursor, Mapping) or key not in cursor:
            return None
        cursor = cursor[key]
    return cursor


def _first_env(env: Mapping[str, str], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        value = env.get(alias)
        if value not in (None, ""):
            return value
    return None


def _first_present(mapping: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value not in (None, ""):
            return value
    return None


def _coerce_env_value(dotted_key: str, value: str) -> Any:
    if dotted_key in {
        "dss.insecure_tls",
        "dss.fallback_to_home_config",
    }:
        return _bool_or_default(value, default=False)
    if dotted_key == "defaults.webapp_smoke_timeout_seconds":
        return int(value)
    return value


def _bool_or_default(value: Any, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return bool(value)


def _none_if_blank(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
