from __future__ import annotations

import os
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from testcontainers.community.postgres import PostgresContainer

from strategist.tests.integration.persistence._migration_db import (
    alembic_config,
    columns,
    create_database,
    drop_database,
    psycopg_url,
    rows,
)

PREVIOUS_REVISION = "2026_11_24_0001"
REVISION = "2026_12_05_0001"
USER_ID = uuid4()
CONVERSATION_ID = uuid4()
ANALYSIS_ID = "4XlEvvr"


def _seed_old_shape(url: str) -> None:
    with psycopg.connect(psycopg_url(url), autocommit=True) as connection:
        connection.execute("INSERT INTO users (id) VALUES (%s)", (str(USER_ID),))
        connection.execute(
            "INSERT INTO conversations (id, user_id, site_id, name) "
            "VALUES (%s, %s, 'plasmodb', 'heat shock')",
            (str(CONVERSATION_ID), str(USER_ID)),
        )
        connection.execute(
            "INSERT INTO conversation_analyses "
            "(conversation_id, site_id, dataset_id, analysis_id, revision, subset_previewed) "
            "VALUES (%s, 'plasmodb', 'DS_e973eadd57', %s, 3, true)",
            (str(CONVERSATION_ID), ANALYSIS_ID),
        )


@pytest.fixture
def seeded_database(
    database_url: str,
    postgres_container: PostgresContainer | None,
) -> Iterator[str]:
    """A database one revision back, holding a previewed analysis."""
    del database_url, postgres_container

    base_url = os.environ["DATABASE_URL"]
    name = "strategist_test_analysis_no_preview_flag"
    url = create_database(base_url, name)
    command.upgrade(alembic_config(url), PREVIOUS_REVISION)
    _seed_old_shape(url)
    yield url
    drop_database(base_url, name)


def test_the_upgrade_drops_the_flag_and_keeps_the_binding(seeded_database: str) -> None:
    command.upgrade(alembic_config(seeded_database), REVISION)

    assert "subset_previewed" not in columns(seeded_database, "conversation_analyses")
    assert rows(
        seeded_database,
        "SELECT analysis_id, revision FROM conversation_analyses "
        "WHERE conversation_id = %s",
        (str(CONVERSATION_ID),),
    ) == [(ANALYSIS_ID, 3)]


def test_the_downgrade_restores_the_flag_as_unpreviewed(seeded_database: str) -> None:
    command.upgrade(alembic_config(seeded_database), REVISION)

    command.downgrade(alembic_config(seeded_database), PREVIOUS_REVISION)

    assert rows(
        seeded_database,
        "SELECT subset_previewed FROM conversation_analyses WHERE conversation_id = %s",
        (str(CONVERSATION_ID),),
    ) == [(False,)]
