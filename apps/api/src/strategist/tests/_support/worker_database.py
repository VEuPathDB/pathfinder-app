from __future__ import annotations

import os
from uuid import uuid4

import psycopg
from psycopg.sql import SQL, Identifier
from sqlalchemy.engine import make_url

RUN_VARIABLE = "STRATEGIST_TEST_RUN"
_RUN_LENGTH = 8


def _run() -> str:
    return os.environ.setdefault(RUN_VARIABLE, uuid4().hex)[:_RUN_LENGTH]


def _suffix() -> str:
    worker = os.environ.get("PYTEST_XDIST_WORKER", "")
    return "_".join(["", _run(), *([worker] if worker else [])])


def _unscoped(name: str) -> str:
    for suffix in (_suffix(), f"_{_run()}"):
        if name.endswith(suffix):
            return name.removesuffix(suffix)
    return name


def worker_scoped(name: str) -> str:
    return f"{_unscoped(name)}{_suffix()}"


def worker_database_url(url: str) -> str:
    parsed = make_url(url)
    return parsed.set(database=worker_scoped(str(parsed.database))).render_as_string(
        hide_password=False
    )


def shared_database_url(url: str) -> str:
    parsed = make_url(url)
    name = str(parsed.database)
    if _unscoped(name) == name:
        return url
    return parsed.set(database=_unscoped(name)).render_as_string(hide_password=False)


def _on_server(url: str, *statements: SQL) -> None:
    shared = shared_database_url(url)
    if url == shared:
        return
    server = make_url(shared).set(drivername="postgresql")
    name = Identifier(str(make_url(url).database))
    with psycopg.connect(
        server.render_as_string(hide_password=False), autocommit=True
    ) as connection:
        for statement in statements:
            connection.execute(statement.format(name))


def create_worker_database(url: str) -> None:
    _on_server(
        url,
        SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)"),
        SQL("CREATE DATABASE {}"),
    )


def drop_worker_database(url: str) -> None:
    _on_server(url, SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)"))
