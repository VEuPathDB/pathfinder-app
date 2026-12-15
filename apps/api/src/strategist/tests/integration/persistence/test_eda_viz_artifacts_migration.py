from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from alembic import command
from testcontainers.community.postgres import PostgresContainer

from strategist.tests.integration.persistence._migration_db import (
    alembic_config,
    create_database,
    drop_database,
    tables,
)

PREVIOUS_REVISION = "2026_12_05_0003"
REVISION = "2026_12_15_0001"


@pytest.fixture
def database(
    database_url: str,
    postgres_container: PostgresContainer | None,
) -> Iterator[str]:
    del database_url, postgres_container
    base_url = os.environ["DATABASE_URL"]
    name = "strategist_test_eda_viz_artifacts"
    url = create_database(base_url, name)
    command.upgrade(alembic_config(url), PREVIOUS_REVISION)
    yield url
    drop_database(base_url, name)


def test_upgrade_creates_eda_viz_artifacts_table(database: str) -> None:
    command.upgrade(alembic_config(database), REVISION)
    assert "eda_viz_artifacts" in tables(database)


def test_downgrade_drops_eda_viz_artifacts_table(database: str) -> None:
    command.upgrade(alembic_config(database), REVISION)
    command.downgrade(alembic_config(database), PREVIOUS_REVISION)
    assert "eda_viz_artifacts" not in tables(database)
