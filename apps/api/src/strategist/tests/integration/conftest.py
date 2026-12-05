"""Fixtures the whole integration tier shares."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Iterator

import pytest
from assistant_core.platform.context import application_id_ctx
from assistant_core.registry import (
    install_assistant_registry,
    reset_assistant_registry,
)
from assistant_core.tasks.completion_turn import (
    install_completion_turn,
    reset_completion_turn,
)
from assistant_core.tasks.job_context import (
    install_durable_job_context,
    reset_durable_job_context,
)
from assistant_core.tasks.runner import install_worker_context, reset_worker_context
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.community.postgres import PostgresContainer

from strategist.assistants.registry import get_assistant_registry
from strategist.jobs.app import procrastinate_app
from strategist.jobs.completion import open_completion_turn
from strategist.jobs.job_context import TurnJobContext
from strategist.jobs.runtime import build_worker_context
from strategist.platform.identity import APPLICATION_ID
from strategist.tests._support.account_lease import the_account_shared
from strategist.tests._support.catalog_writes import clear_catalog_writes
from strategist.tests._support.declared_record_types import (
    serve_declared_record_types,
)
from strategist.tests._support.eda_subset_search_doubles import (
    serve_plasmodb_subset_searches,
)
from strategist.tests._support.network_guard import refuse_veupathdb
from strategist.tests._support.organism_reads import serve_catalog_marks
from strategist.tests._support.record_classes import serve_record_classes
from strategist.tests._support.scripted_flow import a_scripted_flow_reads_no_service
from strategist.tests._support.second_assistant import second_assistant
from strategist.tests._support.site_organisms import serve_planned_organisms


@pytest.fixture(autouse=True)
def calling_application() -> Iterator[None]:
    """Act as this application, the way ``resolve_principal`` does.

    A row a fixture inserts outside a request takes the application on the
    context, so the tier names the one every served request names.
    """
    token = application_id_ctx.set(APPLICATION_ID)
    try:
        yield
    finally:
        application_id_ctx.reset(token)


@pytest.fixture(autouse=True)
def the_test_account(request: pytest.FixtureRequest) -> Iterator[None]:
    """A ``live_wdk`` test shares the registered account with every other one."""
    if request.node.get_closest_marker("live_wdk") is None:
        yield
        return
    with the_account_shared():
        yield


@pytest.fixture(autouse=True)
def no_veupathdb(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse every VEuPathDB site to a test that is not ``live_wdk``.

    CI runs this tier with no VEuPathDB credential, so a live read here passes
    only on a machine that holds one. Such a test holds no site login, and it
    reads each search's organism parameter, record classes, site organisms,
    declared record types and EDA-backed searches from the recorded catalog answers.
    """
    if request.node.get_closest_marker("live_wdk") is None:
        refuse_veupathdb(monkeypatch, request.node.nodeid)
        for login in ("WDK_DEV_EMAIL", "WDK_DEV_PASSWORD"):
            monkeypatch.delenv(login, raising=False)
        serve_catalog_marks(monkeypatch)
        serve_record_classes(monkeypatch)
        serve_planned_organisms(monkeypatch)
        serve_declared_record_types(monkeypatch)
        serve_plasmodb_subset_searches(monkeypatch)


@pytest.fixture(scope="session", autouse=True)
def settled_database(postgres_container: PostgresContainer | None) -> None:
    """Settle ``DATABASE_URL`` before the first test of the tier.

    A test that reaches the database through a service, and so requests no
    database fixture of its own, otherwise connects to whatever holds the port.
    """
    del postgres_container


@pytest.fixture(autouse=True)
async def no_catalog_writes(db_engine: AsyncEngine) -> AsyncGenerator[None]:
    await clear_catalog_writes(db_engine)
    yield
    await clear_catalog_writes(db_engine)


@pytest.fixture
async def embedding_vectors_cleaner(db_engine: AsyncEngine) -> AsyncGenerator[None]:
    """Empty the shared vector cache around a test that asserts on it.

    The table is content-addressed, so ``no_catalog_writes`` leaves it: a test
    that re-embeds a whole catalog for every case is a slow test.
    """
    await _truncate_embedding_vectors(db_engine)
    yield
    await _truncate_embedding_vectors(db_engine)


async def _truncate_embedding_vectors(db_engine: AsyncEngine) -> None:
    async with db_engine.begin() as conn:
        await conn.exec_driver_sql("TRUNCATE TABLE embedding_vectors")


@pytest.fixture
def helper_assistant(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    with second_assistant(monkeypatch):
        yield


@pytest.fixture
def worker_seams() -> Iterator[None]:
    """Install what ``jobs/worker.py`` installs, so a durable body runs here."""
    install_durable_job_context(TurnJobContext())
    install_worker_context(build_worker_context)
    install_completion_turn(open_completion_turn)
    install_assistant_registry(get_assistant_registry())
    try:
        yield
    finally:
        reset_durable_job_context()
        reset_worker_context()
        reset_completion_turn()
        reset_assistant_registry()


@pytest.fixture(autouse=True)
async def open_job_queue(patch_app_db_engine: None) -> AsyncGenerator[None]:
    """Hold the test database's job queue open, as every served process does.

    A strategy write defers a job, so a test that commits without the queue
    fails with the queue closed rather than on what it tests.
    """
    del patch_app_db_engine
    async with procrastinate_app.open_async():
        yield


__all__ = ["a_scripted_flow_reads_no_service"]
