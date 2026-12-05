"""A veupathdb-wdk-mcp process the tier serves, on the installed release and its catalog snapshots."""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import veupathdb_mcp
from packaging.version import Version

from strategist.platform.identity import (
    FORMER_INTERNAL_STRATEGY_NAME_PREFIXES,
    INTERNAL_STRATEGY_NAME_PREFIX,
)
from strategist.platform.stage_sites import SITES_CONFIG_VARIABLE, live_sites_file
from strategist.tests._support.decisions import OFFLINE_OPENAI_KEY
from strategist.tests.integration.mcp._served import (
    SERVICE_TOKENS_VARIABLE,
    SITE,
    URL_VARIABLE,
)

SNAPSHOTS = "https://raw.githubusercontent.com/VEuPathDB/ai-wdk-mcp"
SNAPSHOT_SITES = (SITE, "orthomcl")
HEALTH_SECONDS = 60.0
STOP_SECONDS = 10.0
LOG_TAIL = 4000


def release_tag(version: str) -> str:
    parsed = Version(version)
    release = ".".join(str(part) for part in parsed.release)
    if parsed.pre is None:
        return f"v{release}"
    label, number = parsed.pre
    return f"v{release}-{label}{number}"


def snapshot_url(tag: str, site: str) -> str:
    return f"{SNAPSHOTS}/{tag}/data/catalogs/{site}.json"


def server_environment(
    base: Mapping[str, str],
    *,
    port: int,
    service_tokens: str,
    catalogs: Path,
) -> dict[str, str]:
    if base.get("OPENAI_API_KEY", "") in ("", OFFLINE_OPENAI_KEY):
        pytest.fail(
            "the served veupathdb-wdk-mcp needs the environment's OPENAI_API_KEY"
        )
    return {
        **base,
        "WDK_MCP_PORT": str(port),
        "WDK_MCP_BASE_URL": f"http://127.0.0.1:{port}",
        "WDK_MCP_SERVICE_TOKENS": service_tokens,
        "CATALOG_CACHE_DIR": str(catalogs),
        "CATALOG_REFRESH_ENABLED": "false",
        "EMBEDDING_INDEX_SYNC_ENABLED": "false",
        "VEUPATHDB_INTERNAL_STRATEGY_NAME_PREFIX": INTERNAL_STRATEGY_NAME_PREFIX,
        "VEUPATHDB_FORMER_INTERNAL_STRATEGY_NAME_PREFIXES": json.dumps(
            list(FORMER_INTERNAL_STRATEGY_NAME_PREFIXES)
        ),
    }


def release_snapshots() -> Path:
    tag = release_tag(veupathdb_mcp.__version__)
    directory = Path(tempfile.gettempdir()) / "strategist-wdk-mcp-catalogs" / tag
    directory.mkdir(parents=True, exist_ok=True)
    for site in SNAPSHOT_SITES:
        target = directory / f"{site}.json"
        if target.is_file():
            continue
        answer = httpx.get(snapshot_url(tag, site), timeout=120.0)
        answer.raise_for_status()
        partial = target.with_suffix(f".{os.getpid()}.part")
        partial.write_bytes(answer.content)
        partial.replace(target)
    return directory


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


def _healthy(process: subprocess.Popen[bytes], port: int, log: Path) -> None:
    deadline = time.monotonic() + HEALTH_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=2.0).is_success:
                return
        except httpx.TransportError:
            time.sleep(0.5)
    pytest.fail(
        f"veupathdb-wdk-mcp did not answer on {port}:\n{log.read_text()[-LOG_TAIL:]}"
    )


@contextmanager
def served_wdk_mcp(directory: Path) -> Iterator[str]:
    """Serve one process for the session, and name it to every reader."""
    port = _free_port()
    tokens = f"strategist-test:{secrets.token_hex(24)}"
    environment = server_environment(
        {**os.environ, SITES_CONFIG_VARIABLE: str(live_sites_file())},
        port=port,
        service_tokens=tokens,
        catalogs=release_snapshots(),
    )
    log = directory / "wdk-mcp.log"
    url = f"http://127.0.0.1:{port}/mcp"
    with (
        log.open("wb") as output,
        subprocess.Popen(
            [sys.executable, "-m", "veupathdb_mcp"],
            env=environment,
            stdout=output,
            stderr=subprocess.STDOUT,
        ) as process,
        pytest.MonkeyPatch.context() as patched,
    ):
        try:
            _healthy(process, port, log)
            patched.setenv(URL_VARIABLE, url)
            patched.setenv(SERVICE_TOKENS_VARIABLE, tokens)
            yield url
        finally:
            process.terminate()
            try:
                process.wait(STOP_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
