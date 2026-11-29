from __future__ import annotations

import os
import signal
import threading
from collections.abc import Iterator

import pytest

from app.worker.registry import REGISTRY, Job, JobRegistry
from app.worker.runner import WorkerRunner, install_signal_handlers


def _run_in_thread(runner: WorkerRunner, timeout: float = 5.0) -> None:
    thread = threading.Thread(target=runner.run, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        runner.stop()
        thread.join(1)
        pytest.fail("worker loop did not stop")


def test_default_registry_is_empty() -> None:
    assert REGISTRY.jobs() == ()


def test_registry_rejects_duplicates_and_bad_intervals() -> None:
    reg = JobRegistry()
    reg.register(Job("a", 1, lambda: None))
    with pytest.raises(ValueError, match="already registered"):
        reg.register(Job("a", 1, lambda: None))
    with pytest.raises(ValueError, match="positive"):
        reg.register(Job("b", 0, lambda: None))


def test_empty_worker_heartbeats_and_stops(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", logger="voicekhata.worker")
    runner = WorkerRunner(JobRegistry(), heartbeat_seconds=0.01)
    timer = threading.Timer(0.05, runner.stop)
    timer.start()
    _run_in_thread(runner)
    timer.cancel()
    assert caplog.text.count("worker heartbeat") >= 2
    assert "worker stopped cleanly" in caplog.text


def test_jobs_run_and_failures_do_not_kill_the_loop(caplog: pytest.LogCaptureFixture) -> None:
    ran: list[str] = []
    reg = JobRegistry()
    runner = WorkerRunner(reg, heartbeat_seconds=60)

    def boom() -> None:
        ran.append("boom")
        raise RuntimeError("job exploded")

    def good() -> None:
        ran.append("good")
        if ran.count("good") >= 3:
            runner.stop()

    reg.register(Job("boom", 0.001, boom))
    reg.register(Job("good", 0.001, good))
    _run_in_thread(runner)
    assert ran.count("good") == 3
    assert ran.count("boom") >= 2  # kept running after the first failure
    assert "job boom failed" in caplog.text


@pytest.fixture
def restore_signals() -> Iterator[None]:
    old_term = signal.getsignal(signal.SIGTERM)
    old_int = signal.getsignal(signal.SIGINT)
    yield
    signal.signal(signal.SIGTERM, old_term)
    signal.signal(signal.SIGINT, old_int)


@pytest.mark.usefixtures("restore_signals")
def test_sigterm_requests_clean_stop() -> None:
    runner = WorkerRunner(JobRegistry(), heartbeat_seconds=60)
    install_signal_handlers(runner)
    os.kill(os.getpid(), signal.SIGTERM)
    assert runner.stopping
