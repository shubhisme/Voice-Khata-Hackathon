"""Mock detection: every combination of keys, plus MOCK_MODE overrides."""

from __future__ import annotations

import itertools
from collections.abc import Callable

import pytest

from app.config import Settings
from app.modes import Mode, detect_modes

GROQ = {"groq_api_key": "gsk_x", "groq_llm_model": "llm-model", "groq_stt_model": "stt-model"}
TWILIO = {
    "twilio_account_sid": "ACxxxx",
    "twilio_auth_token": "tok",
    "twilio_whatsapp_from": "whatsapp:+14155238886",
}
ALL_REAL = {**GROQ, **TWILIO, "indic_stt_url": "https://example.invalid/stt"}


def _subsets(keys: dict[str, str]) -> list[dict[str, str]]:
    names = list(keys)
    return [
        {n: keys[n] for n in combo}
        for r in range(len(names) + 1)
        for combo in itertools.combinations(names, r)
    ]


def test_no_keys_means_everything_mock(make_settings: Callable[..., Settings]) -> None:
    modes = detect_modes(make_settings())
    assert all(state.mode is Mode.MOCK for _, state in modes.items())
    assert modes.any_mock
    assert not modes.forced_mock
    assert modes.llm.missing_env == ("GROQ_API_KEY", "GROQ_LLM_MODEL")
    assert modes.stt.missing_env == ("GROQ_API_KEY", "GROQ_STT_MODEL")
    assert modes.whatsapp.missing_env == (
        "TWILIO_ACCOUNT_SID",
        "TWILIO_AUTH_TOKEN",
        "TWILIO_WHATSAPP_FROM",
    )
    assert modes.indic_stt.missing_env == ("INDIC_STT_URL",)


@pytest.mark.parametrize("env", _subsets(GROQ))
def test_groq_combinations(make_settings: Callable[..., Settings], env: dict[str, str]) -> None:
    modes = detect_modes(make_settings(**env))
    has_key = "groq_api_key" in env
    assert modes.llm.is_real == (has_key and "groq_llm_model" in env)
    assert modes.stt.is_real == (has_key and "groq_stt_model" in env)


@pytest.mark.parametrize("env", _subsets(TWILIO))
def test_twilio_combinations(make_settings: Callable[..., Settings], env: dict[str, str]) -> None:
    modes = detect_modes(make_settings(**env))
    assert modes.whatsapp.is_real == (len(env) == 3)
    assert len(modes.whatsapp.missing_env) == 3 - len(env)


@pytest.mark.parametrize(("url", "real"), [(None, False), ("", False), ("https://x.invalid", True)])
def test_indic_stt(make_settings: Callable[..., Settings], url: str | None, real: bool) -> None:
    env = {} if url is None else {"indic_stt_url": url}
    assert detect_modes(make_settings(**env)).indic_stt.is_real is real


def test_all_keys_present_means_all_real(make_settings: Callable[..., Settings]) -> None:
    modes = detect_modes(make_settings(**ALL_REAL))
    assert all(state.is_real for _, state in modes.items())
    assert not modes.any_mock


@pytest.mark.parametrize("value", ["false", ""])
def test_mock_mode_false_or_blank_means_auto_detect(
    make_settings: Callable[..., Settings], value: str
) -> None:
    modes = detect_modes(make_settings(mock_mode=value, **ALL_REAL))
    assert not modes.forced_mock
    assert not modes.any_mock


def test_mock_mode_false_cannot_make_missing_keys_real(
    make_settings: Callable[..., Settings],
) -> None:
    modes = detect_modes(make_settings(mock_mode="false"))
    assert all(state.mode is Mode.MOCK for _, state in modes.items())


def test_mock_mode_true_overrides_real_keys(make_settings: Callable[..., Settings]) -> None:
    modes = detect_modes(make_settings(mock_mode="true", **ALL_REAL))
    assert modes.forced_mock
    for _, state in modes.items():
        assert state.mode is Mode.MOCK
        assert state.forced_mock
        assert state.missing_env == ()  # keys exist; mock only because forced


def test_partial_mix_is_independent_per_integration(
    make_settings: Callable[..., Settings],
) -> None:
    # Key + LLM model only: LLM real, STT mock, WhatsApp partial -> mock.
    modes = detect_modes(
        make_settings(
            groq_api_key="k", groq_llm_model="m", twilio_account_sid="AC", twilio_auth_token="t"
        )
    )
    assert modes.llm.is_real
    assert not modes.stt.is_real
    assert modes.stt.missing_env == ("GROQ_STT_MODEL",)
    assert not modes.whatsapp.is_real
    assert modes.whatsapp.missing_env == ("TWILIO_WHATSAPP_FROM",)
    assert modes.any_mock
