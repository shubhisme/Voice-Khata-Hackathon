"""``resolve_dates``: promise phrases become dates, in code (feature 05).

For each udhaar entry with a ``promise_phrase`` and no date yet, ``resolve_promise`` reads the
phrase against today's date in Asia/Kolkata (from the turn's clock). A resolved phrase sets
``promise_date``; the phrase itself is never changed. An unresolved one is left for
``clarify_date`` (the graph routes there), which asks after the customer and amount questions.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from app.graph.state import TurnContext, TurnState, dump_entries, entries_of
from app.nodes.clarify import needs_date
from app.services.dates import resolve_promise, today_ist


def resolve_dates(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    entries = entries_of(state)
    today = today_ist(runtime.context.now())
    for entry in entries:
        if needs_date(entry):
            entry.promise_date = resolve_promise(entry.promise_phrase or "", today=today).date
    return {"entries": dump_entries(entries)}
