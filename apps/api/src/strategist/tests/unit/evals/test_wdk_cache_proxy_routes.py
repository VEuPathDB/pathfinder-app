"""Unit tests for cache-proxy route boundaries, root bypass, and column reports."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import httpx
import pytest

from strategist.devtools.wdk_cache_proxy import (
    MutableCacheStats,
    ProxyServices,
    ProxyTarget,
    _NoOpCookieJar,
    build_site_proxy_app,
)
from strategist.evals.wdk_cache import CanonicalTreeTracker, SemanticWdkCache


class _RoutesUpstream:
    """Minimal WDK upstream stub tracking calls and outbound cookie headers."""

    def __init__(self) -> None:
        self.calls: Counter[tuple[str, str]] = Counter()
        self.next_step_id = 100
        self.guest_cookie_seq = 0
        self.seen_cookie_headers: list[str] = []

    async def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls[(request.method, path)] += 1
        self.seen_cookie_headers.append(request.headers.get("cookie", ""))
        if path == "/service":
            self.guest_cookie_seq += 1
            return httpx.Response(
                200,
                json={"buildNumber": "71", "releaseVersion": "71"},
                headers={
                    "Set-Cookie": (
                        f"Authorization=guest-token-{self.guest_cookie_seq}; Path=/"
                    )
                },
            )
        if path == "/service/users/42/steps" and request.method == "POST":
            self.next_step_id += 1
            return httpx.Response(200, json={"id": self.next_step_id})
        if "/columns/" in path and "/reports/" in path and request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "histogram": [{"value": "Plasmodium falciparum 3D7", "count": 479}]
                },
            )
        if path == "/service/record-types/transcript" and request.method == "GET":
            return httpx.Response(
                200, json={"urlSegment": "transcript", "attributes": []}
            )
        return httpx.Response(404, json={"path": path})


@pytest.mark.asyncio
async def test_proxy_never_caches_service_root_or_shares_cookies(
    tmp_path: Path,
) -> None:
    upstream = _RoutesUpstream()
    cache = SemanticWdkCache(tmp_path / "wdk.sqlite")
    tracker = CanonicalTreeTracker()
    stats = MutableCacheStats()
    upstream_client = httpx.AsyncClient(
        transport=httpx.MockTransport(upstream.handle),
        base_url="https://upstream.test",
        follow_redirects=False,
        cookies=_NoOpCookieJar(),
    )
    app = build_site_proxy_app(
        ProxyTarget(
            site_id="plasmodb",
            upstream_origin="https://upstream.test",
            service_prefix="/service",
            upstream_client=upstream_client,
        ),
        ProxyServices(cache=cache, tracker=tracker, stats=stats),
    )

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://proxy.test",
        ) as client_a:
            r1 = await client_a.get("/service")
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://proxy.test",
        ) as client_b:
            r2 = await client_b.get("/service")
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.headers.get_list("set-cookie") == [
            "Authorization=guest-token-1; Path=/"
        ]
        assert r2.headers.get_list("set-cookie") == [
            "Authorization=guest-token-2; Path=/"
        ]
        assert upstream.calls[("GET", "/service")] == 2
        assert upstream.seen_cookie_headers == ["", ""]
        assert stats.hits == 0
    finally:
        await upstream_client.aclose()
        cache.close()


@pytest.mark.asyncio
async def test_proxy_caches_record_type_and_column_reports(tmp_path: Path) -> None:
    upstream = _RoutesUpstream()
    cache = SemanticWdkCache(tmp_path / "wdk.sqlite")
    tracker = CanonicalTreeTracker()
    stats = MutableCacheStats()
    upstream_client = httpx.AsyncClient(
        transport=httpx.MockTransport(upstream.handle),
        base_url="https://upstream.test",
    )
    app = build_site_proxy_app(
        ProxyTarget(
            site_id="plasmodb",
            upstream_origin="https://upstream.test",
            service_prefix="/service",
            upstream_client=upstream_client,
        ),
        ProxyServices(cache=cache, tracker=tracker, stats=stats),
    )

    rt_path = "/service/record-types/transcript"
    col_stateless = (
        "/service/record-types/transcript/searches/GenesWithSignalPeptide/"
        "columns/organism/reports/byValue"
    )
    col_body: dict[str, object] = {
        "searchConfig": {"parameters": {}},
        "reportConfig": {},
    }

    try:
        async with httpx.AsyncClient(
            base_url="http://proxy.test",
            transport=httpx.ASGITransport(app=app),
        ) as client:
            assert (await client.get(rt_path)).status_code == 200
            assert (await client.get(rt_path)).status_code == 200
            assert upstream.calls[("GET", rt_path)] == 1

            c1 = await client.post(col_stateless, json=col_body)
            c2 = await client.post(col_stateless, json=col_body)
            assert c1.status_code == 200
            assert c2.json() == c1.json()
            assert upstream.calls[("POST", col_stateless)] == 1

            s1 = await client.post(
                "/service/users/42/steps",
                json={
                    "searchName": "GenesWithSignalPeptide",
                    "searchConfig": {"parameters": {"organism": "3D7"}},
                },
            )
            step1 = s1.json()["id"]
            r1 = await client.post(
                f"/service/users/42/steps/{step1}/columns/chromosome/reports/byValue",
                json={"reportConfig": {}},
            )
            assert r1.status_code == 200
            assert (
                upstream.calls[
                    (
                        "POST",
                        f"/service/users/42/steps/{step1}/columns/chromosome/reports/byValue",
                    )
                ]
                == 1
            )

            s2 = await client.post(
                "/service/users/42/steps",
                json={
                    "searchName": "GenesWithSignalPeptide",
                    "searchConfig": {"parameters": {"organism": "3D7"}},
                },
            )
            step2 = s2.json()["id"]
            assert step2 != step1
            r2 = await client.post(
                f"/service/users/42/steps/{step2}/columns/chromosome/reports/byValue",
                json={"reportConfig": {}},
            )
            assert r2.status_code == 200
            assert r2.json() == r1.json()
            assert (
                upstream.calls[
                    (
                        "POST",
                        f"/service/users/42/steps/{step2}/columns/chromosome/reports/byValue",
                    )
                ]
                == 0
            )
    finally:
        await upstream_client.aclose()
        cache.close()
