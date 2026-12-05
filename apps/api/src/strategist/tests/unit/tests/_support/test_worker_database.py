from __future__ import annotations

import pytest

from strategist.tests._support.worker_database import (
    RUN_VARIABLE,
    shared_database_url,
    worker_database_url,
    worker_scoped,
)

_SHARED = "postgresql+asyncpg://postgres:postgres@localhost:5432/strategist_test"
_AT = "postgresql+asyncpg://postgres:postgres@localhost:5432/"


@pytest.fixture
def serial_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
    monkeypatch.setenv(RUN_VARIABLE, "5e7a1c0b9d2f4e6a")


@pytest.fixture
def xdist_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(RUN_VARIABLE, "0f3b9c2d8e1a4b7c")


@pytest.mark.usefixtures("serial_run")
def test_a_serial_run_names_a_database_of_its_own() -> None:
    assert worker_scoped("strategist_test_three_chains") == (
        "strategist_test_three_chains_5e7a1c0b"
    )
    assert worker_database_url(_SHARED) == f"{_AT}strategist_test_5e7a1c0b"


@pytest.mark.usefixtures("serial_run")
def test_two_serial_runs_never_share_a_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = worker_database_url(_SHARED)
    monkeypatch.setenv(RUN_VARIABLE, "c41d0e9f7b3a2c18")
    second = worker_database_url(_SHARED)

    assert (first, second) == (
        f"{_AT}strategist_test_5e7a1c0b",
        f"{_AT}strategist_test_c41d0e9f",
    )


@pytest.mark.usefixtures("serial_run")
def test_a_serial_run_keeps_the_token_it_drew(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(RUN_VARIABLE)

    assert worker_database_url(_SHARED) == worker_database_url(_SHARED)


@pytest.mark.usefixtures("xdist_run")
def test_a_worker_names_a_database_of_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw3")

    assert worker_scoped("strategist_test_three_chains") == (
        "strategist_test_three_chains_0f3b9c2d_gw3"
    )
    assert worker_database_url(_SHARED) == f"{_AT}strategist_test_0f3b9c2d_gw3"


@pytest.mark.usefixtures("xdist_run")
def test_two_workers_never_share_a_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    first = worker_database_url(_SHARED)
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")
    second = worker_database_url(_SHARED)

    assert (first, second) == (
        f"{_AT}strategist_test_0f3b9c2d_gw0",
        f"{_AT}strategist_test_0f3b9c2d_gw1",
    )


@pytest.mark.usefixtures("xdist_run")
def test_two_xdist_runs_never_share_a_worker_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw0")
    first = worker_database_url(_SHARED)
    monkeypatch.setenv(RUN_VARIABLE, "9a8b7c6d5e4f3a2b")
    second = worker_database_url(_SHARED)

    assert (first, second) == (
        f"{_AT}strategist_test_0f3b9c2d_gw0",
        f"{_AT}strategist_test_9a8b7c6d_gw0",
    )


@pytest.mark.usefixtures("xdist_run")
def test_a_worker_database_names_the_shared_one_it_came_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw2")

    assert shared_database_url(worker_database_url(_SHARED)) == _SHARED
    assert shared_database_url(_SHARED) == _SHARED


@pytest.mark.usefixtures("serial_run")
def test_a_serial_run_database_names_the_shared_one_it_came_from() -> None:
    assert shared_database_url(worker_database_url(_SHARED)) == _SHARED
    assert shared_database_url(_SHARED) == _SHARED


def test_a_worker_scopes_the_url_its_controller_scoped_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(RUN_VARIABLE, "0f3b9c2d8e1a4b7c")
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
    controller = worker_database_url(_SHARED)
    monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw1")

    assert (worker_database_url(controller), shared_database_url(controller)) == (
        f"{_AT}strategist_test_0f3b9c2d_gw1",
        _SHARED,
    )
