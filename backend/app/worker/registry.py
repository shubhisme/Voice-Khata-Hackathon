"""Job registry for the worker. ``app.worker.jobs.register_jobs`` fills it at worker start
(feature 08: WhatsApp retries; feature 09 adds reminders)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Job:
    name: str
    interval_seconds: float
    func: Callable[[], None]


class JobRegistry:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def register(self, job: Job) -> None:
        if job.name in self._jobs:
            raise ValueError(f"job already registered: {job.name}")
        if job.interval_seconds <= 0:
            raise ValueError(f"job interval must be positive: {job.name}")
        self._jobs[job.name] = job

    def jobs(self) -> tuple[Job, ...]:
        return tuple(self._jobs.values())


REGISTRY = JobRegistry()
