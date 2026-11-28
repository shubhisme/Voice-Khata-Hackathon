"""LangGraph nodes for the turn graph (``app.graph.build``). One responsibility per node,
each a plain function of ``(state, runtime)`` that returns a partial state update, so every
node is unit-testable without a network.

Real: ``classify_intent``, ``extract_entries``, ``clarify`` (the pause/resume questions),
``persist``, ``undo_correct``, ``compose_reply``.
Stubs, each replaced by a later step: ``resolve_customer`` (04), ``resolve_dates`` (05),
``credit_check`` (10), ``notify_customer`` (08).
"""
