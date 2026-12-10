"""Unit tests for the ASGI semantic read-through WDK and EDA cache proxy."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import httpx
import pytest
from veupathdb.wdk.delayed_result import DELAYED_RESULT_MESSAGE

from strategist.devtools.wdk_cache_proxy import (
    MutableCacheStats,
    ProxyServices,
    ProxyTarget,
    _NoOpCookieJar,
    build_site_proxy_app,
)
from strategist.evals.wdk_cache import CanonicalTreeTracker, SemanticWdkCache


class _FakeUpstream:
    """In-memory mock of WDK + EDA endpoints counting real upstream hits."""

    def __init__(self) -> None:
        self.calls: Counter[tuple[str, str]] = Counter()
        self.next_step_id = 100
        self.next_analysis_id = 500
        self.guest_cookie_seq = 0
        self.seen_cookie_headers: list[str] = []
        self.eda_job_polls = 0
        self.return_delayed = False
        self.fail_next_report = False

    async def _handle_report(self) -> httpx.Response:
        if self.fail_next_report:
            self.fail_next_report = False
            return httpx.Response(500, json={"error": "transient failure"})
        if self.return_delayed:
            return httpx.Response(200, json={"message": DELAYED_RESULT_MESSAGE})
        return httpx.Response(
            200,
            json={
                "meta": {"totalCount": 2},
                "records": [{"id": [{"name": "source_id", "value": "PF3D7_0709000"}]}],
            },
        )

    async def _handle_eda(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/eda/computes/differentialexpression" and request.method == "POST":
            return httpx.Response(
                200, json={"jobID": "job-99", "status": "queued", "owned": True}
            )
        if path == "/eda/jobs/job-99" and request.method == "GET":
            self.eda_job_polls += 1
            status = "complete" if self.eda_job_polls >= 2 else "running"
            return httpx.Response(
                200, json={"jobID": "job-99", "status": status, "owned": True}
            )
        return httpx.Response(404, json={"path": path})

    async def _handle_analysis(
        self, method: str, path: str, body: dict[str, object]
    ) -> httpx.Response:
        if path.endswith("/analyses") and method == "POST":
            self.next_analysis_id += 1
            return httpx.Response(
                200,
                json={
                    "analysisId": self.next_analysis_id,
                    "analysisName": body.get("analysisName", "go-enrichment"),
                    "displayName": "Enrichment",
                    "parameters": body.get("parameters", {}),
                },
            )
        if path.endswith("/result") and method == "POST":
            return httpx.Response(204)
        if path.endswith("/result/status") and method == "GET":
            return httpx.Response(200, json={"status": "COMPLETE"})
        return httpx.Response(
            200, json={"resultData": [{"goId": "GO:0005524", "pValue": 0.001}]}
        )

    async def _handle_wdk_core(
        self, request: httpx.Request, path: str
    ) -> httpx.Response:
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
        if path == "/service/users/current":
            return httpx.Response(200, json={"id": 42, "isGuest": False})
        if path == "/app" and request.method == "GET":
            return httpx.Response(
                302, headers={"Location": "https://upstream.test/app/"}
            )
        if path == "/service/users/42/steps" and request.method == "POST":
            self.next_step_id += 1
            return httpx.Response(200, json={"id": self.next_step_id})
        if path == "/service/users/42/strategies" and request.method == "POST":
            return httpx.Response(200, json={"id": 777})
        return httpx.Response(404, json={"path": path})

    async def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls[(request.method, path)] += 1
        self.seen_cookie_headers.append(request.headers.get("cookie", ""))
        body = json.loads(request.content.decode()) if request.content else {}

        if path.startswith("/eda/"):
            return await self._handle_eda(request)
        if "/analyses" in path:
            return await self._handle_analysis(request.method, path, body)
        if path.endswith("/reports/standard") and request.method == "POST":
            return await self._handle_report()
        return await self._handle_wdk_core(request, path)


def _make_client(
    upstream: _FakeUpstream,
    cache: SemanticWdkCache,
    tracker: CanonicalTreeTracker,
    stats: MutableCacheStats,
) -> httpx.AsyncClient:
    upstream_client = httpx.AsyncClient(
        base_url="https://upstream.test",
        transport=httpx.MockTransport(upstream.handle),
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
    return httpx.AsyncClient(
        base_url="http://proxy.test",
        transport=httpx.ASGITransport(app=app),
    )


@pytest.mark.asyncio
async def test_proxy_caches_stateless_search_report(tmp_path: Path) -> None:
    upstream = _FakeUpstream()
    cache = SemanticWdkCache(tmp_path / "wdk.sqlite")
    tracker = CanonicalTreeTracker()
    stats = MutableCacheStats()
    report_path = (
        "/service/record-types/transcript/searches/GenesByNgsSnps/reports/standard"
    )
    body = {"searchConfig": {"parameters": {"min_maf": "0.05"}}, "reportConfig": {}}

    async with _make_client(upstream, cache, tracker, stats) as client:
        r1 = await client.post(
            report_path, json=body, headers={"Authorization": "secret-tok"}
        )
        r2 = await client.post(
            report_path, json=body, headers={"Authorization": "other-tok"}
        )
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.json() == r2.json()
        assert upstream.calls[("POST", report_path)] == 1
        assert stats.hits == 1
        assert stats.misses >= 1

        # Current user reads must never be cached across callers.
        u1 = await client.get(
            "/service/users/current", headers={"Authorization": "secret-tok"}
        )
        u2 = await client.get(
            "/service/users/current", headers={"Authorization": "other-tok"}
        )
        assert u1.status_code == 200
        assert u2.status_code == 200
        assert upstream.calls[("GET", "/service/users/current")] == 2
    cache.close()


@pytest.mark.asyncio
async def test_proxy_caches_step_reports_across_fresh_step_ids(tmp_path: Path) -> None:
    upstream = _FakeUpstream()
    cache = SemanticWdkCache(tmp_path / "wdk.sqlite")
    tracker = CanonicalTreeTracker()
    stats = MutableCacheStats()

    async with _make_client(upstream, cache, tracker, stats) as client:
        # First run creates step 101 and strategy 777, then runs report.
        s1 = await client.post(
            "/service/users/42/steps",
            json={
                "searchName": "GenesWithSignalPeptide",
                "searchConfig": {"parameters": {"organism": "3D7"}},
            },
        )
        step1 = s1.json()["id"]
        await client.post(
            "/service/users/42/strategies",
            json={"name": "s1", "stepTree": {"stepId": step1}},
        )
        rep1 = await client.post(
            f"/service/users/42/steps/{step1}/reports/standard",
            json={"reportConfig": {"pagination": {"offset": 0, "numRecords": 50}}},
        )
        assert rep1.status_code == 200
        assert (
            upstream.calls[
                ("POST", f"/service/users/42/steps/{step1}/reports/standard")
            ]
            == 1
        )

        # Second run creates step 102 with identical semantics: report hits SQLite cache.
        s2 = await client.post(
            "/service/users/42/steps",
            json={
                "searchName": "GenesWithSignalPeptide",
                "searchConfig": {"parameters": {"organism": "3D7"}},
            },
        )
        step2 = s2.json()["id"]
        assert step2 != step1
        await client.post(
            "/service/users/42/strategies",
            json={"name": "s2", "stepTree": {"stepId": step2}},
        )
        rep2 = await client.post(
            f"/service/users/42/steps/{step2}/reports/standard",
            json={"reportConfig": {"pagination": {"numRecords": 50, "offset": 0}}},
        )
        assert rep2.status_code == 200
        assert rep2.json() == rep1.json()
        assert (
            upstream.calls[
                ("POST", f"/service/users/42/steps/{step2}/reports/standard")
            ]
            == 0
        )
    cache.close()


@pytest.mark.asyncio
async def test_proxy_caches_step_analyses_and_eda_computes(tmp_path: Path) -> None:
    upstream = _FakeUpstream()
    cache = SemanticWdkCache(tmp_path / "wdk.sqlite")
    tracker = CanonicalTreeTracker()
    stats = MutableCacheStats()

    async with _make_client(upstream, cache, tracker, stats) as client:
        # First analysis run executes upstream.
        s1 = await client.post(
            "/service/users/42/steps",
            json={
                "searchName": "GenesWithSignalPeptide",
                "searchConfig": {"parameters": {"organism": "3D7"}},
            },
        )
        step1 = s1.json()["id"]
        a1 = await client.post(
            f"/service/users/42/steps/{step1}/analyses",
            json={
                "analysisName": "go-enrichment",
                "displayName": "A1",
                "parameters": {"pValueCutoff": "0.05"},
            },
        )
        aid1 = a1.json()["analysisId"]
        assert (
            await client.post(f"/service/users/42/steps/{step1}/analyses/{aid1}/result")
        ).status_code == 204
        assert (
            await client.get(
                f"/service/users/42/steps/{step1}/analyses/{aid1}/result/status"
            )
        ).json() == {"status": "COMPLETE"}
        res1 = await client.get(
            f"/service/users/42/steps/{step1}/analyses/{aid1}/result"
        )
        assert res1.json()["resultData"][0]["goId"] == "GO:0005524"

        # Second run on fresh stepId/analysisId skips upstream POST /result, GET /status, GET /result.
        s2 = await client.post(
            "/service/users/42/steps",
            json={
                "searchName": "GenesWithSignalPeptide",
                "searchConfig": {"parameters": {"organism": "3D7"}},
            },
        )
        step2 = s2.json()["id"]
        a2 = await client.post(
            f"/service/users/42/steps/{step2}/analyses",
            json={
                "analysisName": "go-enrichment",
                "displayName": "A2",
                "parameters": {"pValueCutoff": "0.05"},
            },
        )
        aid2 = a2.json()["analysisId"]
        assert (
            await client.post(f"/service/users/42/steps/{step2}/analyses/{aid2}/result")
        ).status_code == 204
        assert (
            await client.get(
                f"/service/users/42/steps/{step2}/analyses/{aid2}/result/status"
            )
        ).json() == {"status": "COMPLETE"}
        res2 = await client.get(
            f"/service/users/42/steps/{step2}/analyses/{aid2}/result"
        )
        assert res2.json() == res1.json()
        assert (
            upstream.calls[
                ("POST", f"/service/users/42/steps/{step2}/analyses/{aid2}/result")
            ]
            == 0
        )
        assert (
            upstream.calls[
                ("GET", f"/service/users/42/steps/{step2}/analyses/{aid2}/result")
            ]
            == 0
        )

        # EDA compute: queued -> polls until complete -> subsequent submit/lookup returns complete from SQLite.
        compute_body = {
            "studyId": "DS_1",
            "filters": [],
            "derivedVariables": [],
            "config": {"comparator": "sex"},
        }
        j1 = await client.post(
            "/eda/computes/differentialexpression?autostart=true", json=compute_body
        )
        assert j1.json()["status"] == "queued"
        assert (await client.get("/eda/jobs/job-99")).json()["status"] == "running"
        assert (await client.get("/eda/jobs/job-99")).json()["status"] == "complete"

        j2 = await client.post(
            "/eda/computes/differentialexpression?autostart=false", json=compute_body
        )
        assert j2.json()["status"] == "complete"
        assert upstream.calls[("POST", "/eda/computes/differentialexpression")] == 1
    cache.close()


@pytest.mark.asyncio
async def test_proxy_never_caches_errors_or_delayed_results(tmp_path: Path) -> None:
    upstream = _FakeUpstream()
    cache = SemanticWdkCache(tmp_path / "wdk.sqlite")
    tracker = CanonicalTreeTracker()
    stats = MutableCacheStats()
    report_path = (
        "/service/record-types/transcript/searches/GenesByNgsSnps/reports/standard"
    )

    async with _make_client(upstream, cache, tracker, stats) as client:
        upstream.fail_next_report = True
        r_err = await client.post(report_path, json={"req": 1})
        assert r_err.status_code == 500
        r_ok = await client.post(report_path, json={"req": 1})
        assert r_ok.status_code == 200
        assert upstream.calls[("POST", report_path)] == 2

        upstream.return_delayed = True
        r_del1 = await client.post(report_path, json={"req": 2})
        r_del2 = await client.post(report_path, json={"req": 2})
        assert r_del1.json()["message"] == DELAYED_RESULT_MESSAGE
        assert r_del2.json()["message"] == DELAYED_RESULT_MESSAGE
        assert upstream.calls[("POST", report_path)] == 4

        redir = await client.get("/app")
        assert redir.status_code == 302
        assert redir.headers["location"] == "/app/"
    cache.close()


@pytest.mark.asyncio
async def test_proxy_never_caches_service_root_or_shares_cookies(
    tmp_path: Path,
) -> None:
    upstream = _FakeUpstream()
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
