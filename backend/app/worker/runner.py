"""A simple, signal-aware scheduling loop (no external cron, no extra dependency)."""

from __future__ import annotations

import logging
import signal
import threading
import time
from collections.abc import Callable
from types import FrameType

from app.worker.registry import JobRegistry

logger = logging.getLogger("voicekhata.worker")


class WorkerRunner:
    def __init__(
        self,
        registry: JobRegistry,
        *,
        heartbeat_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._registry = registry
        self._heartbeat_seconds = heartbeat_seconds
        self._clock = clock
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    def run(self) -> None:
        jobs = self._registry.jobs()
        start = self._clock()
        next_run = {job.name: start + job.interval_seconds for job in jobs}
        next_heartbeat = start
        logger.info("worker started with %d registered job(s)", len(jobs))

        while not self._stop.is_set():
            now = self._clock()
            if now >= next_heartbeat:
                logger.info("worker heartbeat: alive, %d job(s) registered", len(jobs))
                next_heartbeat = now + self._heartbeat_seconds
            for job in jobs:
                if self._stop.is_set():
                    break
                if now >= next_run[job.name]:
                    self._run_job(job.name, job.func)
                    next_run[job.name] = self._clock() + job.interval_seconds
            wake_at = min([next_heartbeat, *next_run.values()])
            self._stop.wait(max(0.0, wake_at - self._clock()))

        logger.info("worker stopped cleanly")

    @staticmethod
    def _run_job(name: str, func: Callable[[], None]) -> None:
        try:
            func()
        except Exception:
            # One failing job must not kill the worker; it retries on its next interval.
            logger.exception("job %s failed", name)


def install_signal_handlers(runner: WorkerRunner) -> None:
    """SIGTERM (docker stop) and SIGINT (Ctrl-C) ask the loop to finish its current step."""

    def _handle(signum: int, _frame: FrameType | None) -> None:
        logger.info("received %s, shutting down", signal.Signals(signum).name)
        runner.stop()

    signal.signal(signal.SIGTERM, _handle)
    signal.signal(signal.SIGINT, _handle)
