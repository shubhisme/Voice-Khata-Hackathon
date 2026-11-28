"""``resolve_dates``: STUB. Feature 05 (date resolution) replaces this node.

Today it is a pass-through: every entry keeps its ``promise_phrase`` exactly as spoken and
``promise_date`` stays None, so nothing pretends to know the date. The reply says the date
arrives in step 05.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from app.graph.state import TurnContext, TurnState


def resolve_dates(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del state, runtime  # STUB (05): pass-through
    return {}
