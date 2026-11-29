from __future__ import annotations

from collections.abc import Callable

import pytest
from pydantic import ValidationError

from app.config import DEFAULT_DATABASE_URL, DEV_APP_SECRET, Settings


def test_defaults_with_empty_environment() -> None:
    s = Settings()
    assert s.mock_mode is None
    assert s.groq_api_key is None
    assert s.database_url == DEFAULT_DATABASE_URL
    assert s.app_secret.get_secret_value() == DEV_APP_SECRET
    assert s.uses_dev_app_secret
    assert s.ngrok_api_url == "http://ngrok:4040"


def test_blank_values_behave_like_unset(make_settings: Callable[..., Settings]) -> None:
    # Docker Compose turns unset ${VAR:-} into "", which must not count as "configured".
    s = make_settings(
        mock_mode="",
        groq_api_key="",
        groq_llm_model="   ",
        twilio_auth_token="",
        database_url="",
        app_secret="",
        worker_heartbeat_seconds="",
    )
    assert s.mock_mode is None
    assert s.groq_api_key is None
    assert s.groq_llm_model is None
    assert s.twilio_auth_token is None
    assert s.database_url == DEFAULT_DATABASE_URL
    assert s.uses_dev_app_secret
    assert s.worker_heartbeat_seconds == 60


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("true", True), ("TRUE", True), ("1", True), ("false", False), ("0", False)],
)
def test_mock_mode_parsing(
    make_settings: Callable[..., Settings], raw: str, expected: bool
) -> None:
    assert make_settings(mock_mode=raw).mock_mode is expected


def test_invalid_mock_mode_is_rejected(make_settings: Callable[..., Settings]) -> None:
    with pytest.raises(ValidationError):
        make_settings(mock_mode="maybe")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgres://u:p@db:5432/x", "postgresql+psycopg://u:p@db:5432/x"),
        ("postgresql://u:p@db:5432/x", "postgresql+psycopg://u:p@db:5432/x"),
        ("postgresql+psycopg://u:p@db:5432/x", "postgresql+psycopg://u:p@db:5432/x"),
        ("sqlite:///./local.db", "sqlite:///./local.db"),
    ],
)
def test_database_url_uses_psycopg3(
    make_settings: Callable[..., Settings], raw: str, expected: str
) -> None:
    assert make_settings(database_url=raw).database_url == expected


def test_secret_values_lists_only_set_secrets(make_settings: Callable[..., Settings]) -> None:
    s = make_settings(groq_api_key="gsk_test", app_secret="s3cret")
    assert sorted(s.secret_values()) == ["gsk_test", "s3cret"]
    assert "gsk_test" not in repr(s)
