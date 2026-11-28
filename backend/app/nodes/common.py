"""Small helpers shared by the nodes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Final

from langgraph.runtime import Runtime

from app.graph.state import TurnContext, TurnState
from app.models import Language

# Asia/Kolkata has no daylight saving: a fixed offset needs no tzdata in the image.
IST: Final = timezone(timedelta(hours=5, minutes=30), "IST")
PROMPT_ROSTER_SIZE: Final = 30


def roster_names(state: TurnState) -> list[str]:
    return [entry["name"] for entry in state.get("roster", [])]


def language_of(state: TurnState) -> Language:
    return Language(state["shop_language"])


def now_ist_text(now: datetime) -> str:
    """ "2026-11-28 10:05 (Saturday)": the current date and time in Asia/Kolkata."""
    local = now.astimezone(IST)
    return local.strftime("%Y-%m-%d %H:%M (%A)")


def prompt_values(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, str]:
    """What every system prompt gets: IST date and time, shop language, compact roster."""
    names = roster_names(state)[:PROMPT_ROSTER_SIZE]
    return {
        "now_ist": now_ist_text(runtime.context.now()),
        "shop_language": state["shop_language"],
        "roster": "; ".join(names) if names else "(none yet)",
    }
