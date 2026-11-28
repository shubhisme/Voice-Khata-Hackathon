"""``credit_check``: STUB. Feature 10 (reliability score and credit limit) replaces this node.

Today it is a pass-through: no limit is checked and no warning is given.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from app.graph.state import TurnContext, TurnState


def credit_check(state: TurnState, runtime: Runtime[TurnContext]) -> dict[str, Any]:
    del state, runtime  # STUB (10): pass-through
    return {}
