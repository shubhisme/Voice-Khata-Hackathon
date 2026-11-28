"""Seed hook, called by ``scripts/start-api.sh`` on every api start (``python -m app.seed``).

Currently a no-op. Feature 11 (seed data) fills ``run_seed``. It must stay idempotent:
running it on every container start must never duplicate rows.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SeedResult:
    created: int
    skipped_reason: str | None


def run_seed() -> SeedResult:
    """Idempotent seed entry point. Does nothing yet and touches no tables."""
    result = SeedResult(created=0, skipped_reason="no seed data yet (feature 11)")
    logger.info("seed: nothing to do, %s", result.skipped_reason)
    return result
