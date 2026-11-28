"""Job registry for the worker. Empty for now; feature 09 registers reminder jobs here."""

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
