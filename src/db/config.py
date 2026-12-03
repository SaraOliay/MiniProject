"""Database settings read only from the process environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

REQUIRED_ENV = (
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)


class ConfigError(ValueError):
    """Raised when the database environment is missing or invalid."""


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    name: str
    user: str
    password: str
    connect_attempts: int = 5
    backoff_seconds: float = 0.5
    connect_timeout: int = 5

    def __repr__(self) -> str:
        return (
            "DbConfig("
            f"host={self.host!r}, port={self.port!r}, name={self.name!r}, "
            f"user={self.user!r}, password='***', "
            f"connect_attempts={self.connect_attempts!r}, "
            f"backoff_seconds={self.backoff_seconds!r}, "
            f"connect_timeout={self.connect_timeout!r})"
        )


def load_db_config(environ: Mapping[str, str] | None = None) -> DbConfig:
    """Build a connection config from environment variables.

    The mapping is injectable so tests can pass a fake environment. When it is
    omitted, the process environment is used. A ``.env`` file is never read.
    """
    env = os.environ if environ is None else environ
    missing = [name for name in REQUIRED_ENV if not str(env.get(name, "")).strip()]
    if missing:
        raise ConfigError(
            "Missing required environment variables: " + ", ".join(missing)
        )

    port = _positive_int(env, "DB_PORT")
    attempts = _positive_int(env, "DB_CONNECT_ATTEMPTS", default="5")
    timeout = _positive_int(env, "DB_CONNECT_TIMEOUT", default="5")
    backoff = _non_negative_float(env, "DB_CONNECT_BACKOFF_SECONDS", default="0.5")

    return DbConfig(
        host=str(env["DB_HOST"]).strip(),
        port=port,
        name=str(env["DB_NAME"]).strip(),
        user=str(env["DB_USER"]).strip(),
        password=str(env["DB_PASSWORD"]),
        connect_attempts=attempts,
        backoff_seconds=backoff,
        connect_timeout=timeout,
    )


def _positive_int(env: Mapping[str, str], name: str, default: str | None = None) -> int:
    raw = env.get(name, default) if default is not None else env.get(name, "")
    try:
        value = int(str(raw))
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if value < 1:
        raise ConfigError(f"{name} must be >= 1, got {value}")
    return value


def _non_negative_float(
    env: Mapping[str, str], name: str, default: str
) -> float:
    raw = env.get(name, default)
    try:
        value = float(str(raw))
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc
    if value < 0:
        raise ConfigError(f"{name} must be >= 0, got {value}")
    return value
