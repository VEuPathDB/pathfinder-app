"""What every credentialed test of the served endpoint needs, resolved once."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from veupathdb.testing import NO_CREDENTIALS_REASON
from veupathdb_mcp import ServiceTokenRegistry

from strategist.tests.integration.mcp._served import (
    SERVICE_TOKENS_VARIABLE,
    URL_VARIABLE,
    OwnedStep,
    owned_step_for,
)
from strategist.tests.integration.mcp._server_process import served_wdk_mcp


@pytest.fixture(scope="session")
def served_endpoint(
    wdk_registered_token: str | None,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[str]:
    """The endpoint `STRATEGIST_MCP_URL` names, or one this session serves."""
    if wdk_registered_token is None:
        pytest.skip(NO_CREDENTIALS_REASON)
    named = os.environ.get(URL_VARIABLE)
    if named is None:
        with served_wdk_mcp(tmp_path_factory.mktemp("wdk-mcp")) as url:
            yield url
        return
    try:
        httpx.get(named, timeout=5.0)
    except httpx.HTTPError as error:
        pytest.fail(f"veupathdb-wdk-mcp does not answer at {named}: {error}")
    yield named


@pytest.fixture(scope="session")
def service_bearer(served_endpoint: str) -> str:
    """A secret the served endpoint admits as an application."""
    del served_endpoint
    registry = ServiceTokenRegistry.parse(os.environ.get(SERVICE_TOKENS_VARIABLE, ""))
    if not registry.tokens:
        pytest.fail(
            f"service mode needs {SERVICE_TOKENS_VARIABLE}, holding the value the "
            "served process carries"
        )
    return registry.tokens[0].secret


@pytest.fixture
def user_bearer(served_endpoint: str, require_wdk_creds: str) -> str:
    """The registered account's VEuPathDB bearer."""
    del served_endpoint
    return require_wdk_creds


@pytest.fixture
async def owned_step(user_bearer: str) -> AsyncIterator[OwnedStep]:
    async with owned_step_for(user_bearer) as step:
        yield step
