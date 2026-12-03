"""Unit tests for database settings loaded from the environment."""

import pytest

from src.db.config import REQUIRED_ENV, ConfigError, load_db_config


def _env():
    return {
        "DB_HOST": "db",
        "DB_PORT": "5432",
        "DB_NAME": "traffic_violations",
        "DB_USER": "pipeline",
        "DB_PASSWORD": "super-secret-value",
    }


def test_load_db_config_reads_environment():
    config = load_db_config(_env())
    assert config.host == "db"
    assert config.port == 5432
    assert config.name == "traffic_violations"
    assert config.user == "pipeline"
    assert config.password == "super-secret-value"
    assert config.connect_attempts == 5
    assert config.backoff_seconds == 0.5
    assert config.connect_timeout == 5


def test_repr_hides_password():
    config = load_db_config(_env())
    text = repr(config)
    assert "super-secret-value" not in text
    assert "password='***'" in text


def test_missing_password_names_the_variable():
    env = _env()
    env["DB_PASSWORD"] = "   "
    with pytest.raises(ConfigError) as caught:
        load_db_config(env)
    assert "DB_PASSWORD" in str(caught.value)


def test_each_required_variable_is_reported():
    for name in REQUIRED_ENV:
        env = _env()
        del env[name]
        with pytest.raises(ConfigError) as caught:
            load_db_config(env)
        assert name in str(caught.value)


def test_attempts_and_backoff_are_configurable():
    env = _env()
    env["DB_CONNECT_ATTEMPTS"] = "3"
    env["DB_CONNECT_BACKOFF_SECONDS"] = "0.25"
    env["DB_CONNECT_TIMEOUT"] = "2"
    config = load_db_config(env)
    assert config.connect_attempts == 3
    assert config.backoff_seconds == 0.25
    assert config.connect_timeout == 2


def test_invalid_port_is_rejected():
    env = _env()
    env["DB_PORT"] = "not-a-port"
    with pytest.raises(ConfigError) as caught:
        load_db_config(env)
    assert "DB_PORT" in str(caught.value)


def test_attempts_must_be_at_least_one():
    env = _env()
    env["DB_CONNECT_ATTEMPTS"] = "0"
    with pytest.raises(ConfigError) as caught:
        load_db_config(env)
    assert "DB_CONNECT_ATTEMPTS" in str(caught.value)
