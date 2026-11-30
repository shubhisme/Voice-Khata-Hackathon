"""GET /healthz with the DB dependency overridden (no Postgres needed)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app.api.health import get_db_check
from app.db import check_database
from app.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_healthz_ok_when_db_answers(client: TestClient) -> None:
    app.dependency_overrides[get_db_check] = lambda: lambda: True
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_healthz_503_when_db_down(client: TestClient) -> None:
    app.dependency_overrides[get_db_check] = lambda: lambda: False
    response = client.get("/healthz")
    assert response.status_code == 503
    assert response.json() == {"status": "unhealthy", "db": "unreachable"}


def test_check_database_true_on_working_engine() -> None:
    # In-memory SQLite stands in for Postgres; it exercises the same SELECT 1 code path.
    assert check_database(create_engine("sqlite://")) is True


class _BrokenEngine:
    def connect(self) -> object:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_check_database_false_on_error(caplog: pytest.LogCaptureFixture) -> None:
    assert check_database(_BrokenEngine()) is False  # type: ignore[arg-type]
    assert "OperationalError" in caplog.text
