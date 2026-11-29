"""The worker's jobs. ``register_jobs`` is called by ``python -m app.worker`` (not on import, so
``REGISTRY`` stays empty for tests until a process asks for the jobs).

* ``whatsapp_retry`` (feature 08): every 15 s, retry outbox rows that are ``queued`` or
  ``failed`` and untouched for 30 s; after 3 attempts they become ``undeliverable``
  (``app.services.whatsapp.retry_due``). Idempotent across restarts: all state is in the table.

Feature 09 adds its reminder jobs here.
"""

from __future__ import annotations

from app.services import whatsapp
from app.worker.registry import Job, JobRegistry

WHATSAPP_RETRY_INTERVAL_SECONDS = 15.0


def _whatsapp_retry() -> None:
    whatsapp.retry_due()


def register_jobs(registry: JobRegistry) -> None:
    registry.register(Job("whatsapp_retry", WHATSAPP_RETRY_INTERVAL_SECONDS, _whatsapp_retry))
