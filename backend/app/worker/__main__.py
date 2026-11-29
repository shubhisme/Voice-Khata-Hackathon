"""``python -m app.worker``: long-running scheduler process."""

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
    runner = WorkerRunner(REGISTRY, heartbeat_seconds=settings.worker_heartbeat_seconds)
    install_signal_handlers(runner)
    runner.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
