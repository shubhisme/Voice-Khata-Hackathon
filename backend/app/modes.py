"""Mock vs real detection, per integration. The single source of truth for mode.

Rules (AGENTS.md section 1.2, SPEC.md section 8):
- LLM is real only if ``GROQ_API_KEY`` and ``GROQ_LLM_MODEL`` are both set.
- STT is real only if ``GROQ_API_KEY`` and ``GROQ_STT_MODEL`` are both set.
- WhatsApp is real only if all three Twilio variables are set.
- Indic STT is real only if ``INDIC_STT_URL`` is set.
- ``MOCK_MODE=true`` forces every integration to mock, even when keys are present.

"Real" here means "configured for real use". It does not mean the integration code
exists yet; the status page states separately which features are built.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.config import Settings


class Mode(StrEnum):
    MOCK = "mock"
    REAL = "real"


@dataclass(frozen=True, slots=True)
class IntegrationState:
    mode: Mode
    missing_env: tuple[str, ...]
    forced_mock: bool

    @property
    def is_real(self) -> bool:
        return self.mode is Mode.REAL


@dataclass(frozen=True, slots=True)
class IntegrationModes:
    llm: IntegrationState
    stt: IntegrationState
    whatsapp: IntegrationState
    indic_stt: IntegrationState
    forced_mock: bool

    def items(self) -> list[tuple[str, IntegrationState]]:
        return [
            ("llm", self.llm),
            ("stt", self.stt),
            ("whatsapp", self.whatsapp),
            ("indic_stt", self.indic_stt),
        ]

    @property
    def any_mock(self) -> bool:
        return any(not state.is_real for _, state in self.items())


def _state(required: dict[str, bool], *, forced_mock: bool) -> IntegrationState:
    missing = tuple(name for name, present in required.items() if not present)
    mode = Mode.MOCK if forced_mock or missing else Mode.REAL
    return IntegrationState(mode=mode, missing_env=missing, forced_mock=forced_mock)


def detect_modes(settings: Settings) -> IntegrationModes:
    forced = settings.mock_mode is True
    has_groq_key = settings.groq_api_key is not None
    return IntegrationModes(
        llm=_state(
            {"GROQ_API_KEY": has_groq_key, "GROQ_LLM_MODEL": settings.groq_llm_model is not None},
            forced_mock=forced,
        ),
        stt=_state(
            {"GROQ_API_KEY": has_groq_key, "GROQ_STT_MODEL": settings.groq_stt_model is not None},
            forced_mock=forced,
        ),
        whatsapp=_state(
            {
                "TWILIO_ACCOUNT_SID": settings.twilio_account_sid is not None,
                "TWILIO_AUTH_TOKEN": settings.twilio_auth_token is not None,
                "TWILIO_WHATSAPP_FROM": settings.twilio_whatsapp_from is not None,
            },
            forced_mock=forced,
        ),
        indic_stt=_state({"INDIC_STT_URL": settings.indic_stt_url is not None}, forced_mock=forced),
        forced_mock=forced,
    )
