"""``notify_customer``: STUB. Feature 08 (WhatsApp confirmation) replaces this node.

Today it is a no-op: no message is sent to anyone, real or simulated.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from app.graph.state import TurnContext, TurnState


def notify_customer(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del state, runtime  # STUB (08): no-op
    return {}
