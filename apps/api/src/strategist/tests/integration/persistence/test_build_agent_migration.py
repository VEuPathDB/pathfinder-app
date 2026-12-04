from __future__ import annotations

import os
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from testcontainers.community.postgres import PostgresContainer

from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.tests.integration.persistence._migration_db import (
    alembic_config,
    columns,
    create_database,
    drop_database,
    psycopg_url,
    rows,
)

PREVIOUS_REVISION = "2026_11_24_0001"
REVISION = "2026_12_04_0001"


@pytest.fixture
def database(
    database_url: str,
    postgres_container: PostgresContainer | None,
) -> Iterator[str]:
    del database_url, postgres_container
    base_url = os.environ["DATABASE_URL"]
    name = "strategist_test_build_agent"
    url = create_database(base_url, name)
    command.upgrade(alembic_config(url), PREVIOUS_REVISION)
    yield url
    drop_database(base_url, name)


def _thread_with_mode(database: str) -> str:
    user_id, conversation_id = str(uuid4()), str(uuid4())
    with psycopg.connect(psycopg_url(database), autocommit=True) as connection:
        connection.execute("INSERT INTO users (id) VALUES (%s)", (user_id,))
        connection.execute(
            "INSERT INTO conversations (id, user_id, site_id, name, assistant_id) "
            "VALUES (%s, %s, 'plasmodb', 'kinases', %s)",
            (conversation_id, user_id, STRATEGIST_ASSISTANT_ID),
        )
        connection.execute(
            "INSERT INTO conversation_modes (conversation_id, mode) VALUES (%s, 'build')",
            (conversation_id,),
        )
    return conversation_id


def test_a_thread_kept_before_runs_the_pipeline(database: str) -> None:
    conversation_id = _thread_with_mode(database)

    command.upgrade(alembic_config(database), REVISION)

    assert rows(
        database,
        "SELECT mode, build_agent FROM conversation_modes WHERE conversation_id = %s",
        (conversation_id,),
    ) == [("build", "pipeline")]


def test_the_downgrade_drops_the_column(database: str) -> None:
    command.upgrade(alembic_config(database), REVISION)
    command.downgrade(alembic_config(database), PREVIOUS_REVISION)

    assert "build_agent" not in columns(database, "conversation_modes")
