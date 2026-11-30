"""``python -m app.worker``: long-running scheduler process.

Usage:
    python -m app.worker              # Long-running scheduler (normal mode)
    python -m app.worker --run-once   # Run all jobs once and exit (for testing)
"""

import sys

from app.config import get_settings
from app.log import configure_logging, log_startup_banner
from app.modes import detect_modes
from app.worker.jobs import register_jobs
from app.worker.registry import REGISTRY
from app.worker.runner import WorkerRunner, install_signal_handlers


def main() -> int:
    settings = get_settings()
    configure_logging(settings)
    log_startup_banner("worker", settings, detect_modes(settings))
    register_jobs(REGISTRY)

    # --run-once: execute all jobs once and exit (for testing)
    if "--run-once" in sys.argv:
        import logging

        logger = logging.getLogger("voicekhata.worker")
        logger.info("--run-once mode: running all %d job(s) once", len(REGISTRY.jobs()))
        for job in REGISTRY.jobs():
            try:
                logger.info("running job: %s", job.name)
                job.func()
            except Exception:
                logger.exception("job %s failed", job.name)
        logger.info("--run-once mode complete")
        return 0

    # Normal mode: long-running scheduler
    runner = WorkerRunner(REGISTRY, heartbeat_seconds=settings.worker_heartbeat_seconds)
    install_signal_handlers(runner)
    runner.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
