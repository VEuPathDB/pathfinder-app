from __future__ import annotations

import json
from pathlib import Path

import pytest

from strategist.platform.identity import (
    FORMER_INTERNAL_STRATEGY_NAME_PREFIXES,
    INTERNAL_STRATEGY_NAME_PREFIX,
)
from strategist.tests._support.decisions import OFFLINE_OPENAI_KEY
from strategist.tests.integration.mcp._server_process import (
    release_tag,
    server_environment,
    snapshot_url,
)

HOST_KEY = "sk-host-key-for-the-served-process"
TOKENS = "strategist-test:" + "0" * 48


def _environment(base: dict[str, str]) -> dict[str, str]:
    return server_environment(
        base, port=18123, service_tokens=TOKENS, catalogs=Path("/snapshots")
    )


def test_a_prerelease_takes_the_semver_tag_spelling() -> None:
    assert (release_tag("0.9.0b44"), release_tag("1.2.3")) == ("v0.9.0-b44", "v1.2.3")


def test_a_snapshot_is_read_from_the_release_tag() -> None:
    assert snapshot_url("v0.9.0-b44", "plasmodb") == (
        "https://raw.githubusercontent.com/VEuPathDB/ai-wdk-mcp/v0.9.0-b44"
        "/data/catalogs/plasmodb.json"
    )


@pytest.mark.parametrize("key", ["", OFFLINE_OPENAI_KEY])
def test_the_server_needs_the_environments_openai_key(key: str) -> None:
    with pytest.raises(pytest.fail.Exception, match="OPENAI_API_KEY"):
        _environment({"OPENAI_API_KEY": key})


def test_the_server_serves_snapshots_on_its_own_port() -> None:
    environment = _environment({"OPENAI_API_KEY": HOST_KEY, "KEPT": "yes"})

    assert {
        name: environment[name]
        for name in (
            "KEPT",
            "OPENAI_API_KEY",
            "WDK_MCP_PORT",
            "WDK_MCP_BASE_URL",
            "WDK_MCP_SERVICE_TOKENS",
            "CATALOG_CACHE_DIR",
            "CATALOG_REFRESH_ENABLED",
            "EMBEDDING_INDEX_SYNC_ENABLED",
            "VEUPATHDB_INTERNAL_STRATEGY_NAME_PREFIX",
            "VEUPATHDB_FORMER_INTERNAL_STRATEGY_NAME_PREFIXES",
        )
    } == {
        "KEPT": "yes",
        "OPENAI_API_KEY": HOST_KEY,
        "WDK_MCP_PORT": "18123",
        "WDK_MCP_BASE_URL": "http://127.0.0.1:18123",
        "WDK_MCP_SERVICE_TOKENS": TOKENS,
        "CATALOG_CACHE_DIR": "/snapshots",
        "CATALOG_REFRESH_ENABLED": "false",
        "EMBEDDING_INDEX_SYNC_ENABLED": "false",
        "VEUPATHDB_INTERNAL_STRATEGY_NAME_PREFIX": INTERNAL_STRATEGY_NAME_PREFIX,
        "VEUPATHDB_FORMER_INTERNAL_STRATEGY_NAME_PREFIXES": json.dumps(
            list(FORMER_INTERNAL_STRATEGY_NAME_PREFIXES)
        ),
    }
