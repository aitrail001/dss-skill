"""Project-specific exceptions."""


class DKUSkillError(RuntimeError):
    """Base error for the local DSS wrapper."""


class ConfigError(DKUSkillError):
    """Raised when DSS configuration cannot be resolved."""


class ValidationError(DKUSkillError):
    """Raised when CLI or service input is invalid."""


class DSSOperationError(DKUSkillError):
    """Raised when a DSS operation cannot be completed safely."""

