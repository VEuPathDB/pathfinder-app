"""Local semantic read-through WDK and EDA cache proxy for eval runs."""

from __future__ import annotations

import asyncio
import json
import re
import socket
import tempfile
from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from http.cookiejar import Cookie, CookieJar
from pathlib import Path
from types import TracebackType
from urllib.parse import parse_qsl, urlsplit

import httpx
import uvicorn
import yaml
from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route
from veupathdb.wdk.delayed_result import is_delayed_result
from veupathdb.wdk.site_router import SiteConfig, SitesConfig, load_sites_config

from strategist.evals.wdk_cache import (
    CachedResponse,
    CacheStats,
    CanonicalTreeTracker,
    SemanticWdkCache,
    canonical_json_bytes,
    sha256_key,
)

_JSON_VALUE_ADAPTER: TypeAdapter[JsonValue] = TypeAdapter(JsonValue)
_JSON_OBJECT_ADAPTER: TypeAdapter[dict[str, JsonValue]] = TypeAdapter(
    dict[str, JsonValue]
)
_HOP_BY_HOP = frozenset(
    {
        "host",
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "content-length",
        "content-encoding",
    }
)
_HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
_HTTP_OK = 200
_HTTP_NO_CONTENT = 204
_EDA_CACHEABLE_GET = re.compile(r"^/eda/(?:studies(?:/[^/]+)?|permissions)$")
_EDA_CACHEABLE_POST = re.compile(
    r"^/eda/(?:studies/[^/]+/entities/[^/]+/(?:count|variables/[^/]+/distribution)"
    r"|computes/[^/]+/(?:statistics|meta)"
    r"|apps/[^/]+/visualizations/[^/]+)$"
)
_EDA_COMPUTE_SUBMIT = re.compile(r"^/eda/computes/([^/]+)$")
_EDA_JOB_STATUS = re.compile(r"^/eda/jobs/([^/]+)$")


class MutableCacheStats:
    """In-process mutable counters exposed as an immutable ``CacheStats`` snapshot."""

    def __init__(self) -> None:
        self.hits = 0
        self.misses = 0
        self.bypassed = 0

    def snapshot(self) -> CacheStats:
        return CacheStats(hits=self.hits, misses=self.misses, bypassed=self.bypassed)


@dataclass(frozen=True, slots=True)
class ProxyTarget:
    """Upstream site target metadata and HTTP client for one proxied site."""

    site_id: str
    upstream_origin: str
    service_prefix: str
    upstream_client: httpx.AsyncClient


@dataclass(frozen=True, slots=True)
class ProxyServices:
    """Shared cache store, canonical tracker, and metrics across proxied sites."""

    cache: SemanticWdkCache
    tracker: CanonicalTreeTracker
    stats: MutableCacheStats


class _BuildNumber(BaseModel):
    model_config = ConfigDict(extra="ignore")

    buildNumber: str = "unknown"


class _StepCreated(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int


class _AnalysisCreated(BaseModel):
    model_config = ConfigDict(extra="ignore")

    analysisId: int
    analysisName: str = ""
    parameters: dict[str, JsonValue] = {}


class _EdaJobState(BaseModel):
    model_config = ConfigDict(extra="ignore")

    jobID: str
    status: str


def _parse_json_body(raw: bytes) -> JsonValue | None:
    stripped = raw.lstrip()
    if not stripped or stripped[:1] not in (b"{", b"["):
        return None
    return _JSON_VALUE_ADAPTER.validate_json(raw)


def _canonical_body_bytes(raw: bytes, parsed: JsonValue | None) -> bytes:
    if parsed is not None:
        return canonical_json_bytes(parsed)
    return raw


def _sorted_query(query: str) -> str:
    pairs = parse_qsl(query, keep_blank_values=True)
    pairs.sort()
    return json.dumps(pairs, separators=(",", ":"))


def _filtered_request_headers(
    headers: Iterable[tuple[str, str]],
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for k, v in headers:
        lk = k.lower()
        if lk in _HOP_BY_HOP or lk == "accept-encoding":
            continue
        out.append((k, v))
    return out


def _filtered_response_headers(headers: Iterable[tuple[str, str]]) -> dict[str, str]:
    return {
        k: v
        for k, v in headers
        if k.lower() not in _HOP_BY_HOP and k.lower() != "set-cookie"
    }


def _rewritten_location(location: str, upstream_origin: str) -> str:
    parsed = urlsplit(location)
    upstream = urlsplit(upstream_origin)
    if parsed.netloc and parsed.netloc == upstream.netloc:
        rel = parsed.path or "/"
        if parsed.query:
            rel = f"{rel}?{parsed.query}"
        return rel
    return location


def _response_from_upstream(upstream: httpx.Response, upstream_origin: str) -> Response:
    content_type = upstream.headers.get("content-type", "application/octet-stream")
    headers = _filtered_response_headers(upstream.headers.items())
    if "location" in headers:
        headers["location"] = _rewritten_location(headers["location"], upstream_origin)
    elif "Location" in headers:
        headers["Location"] = _rewritten_location(headers["Location"], upstream_origin)
    resp = Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=headers,
        media_type=content_type.split(";")[0].strip(),
    )
    for k, v in upstream.headers.multi_items():
        if k.lower() == "set-cookie":
            resp.raw_headers.append((b"set-cookie", v.encode("latin-1")))
    return resp


class _NoOpCookieJar(CookieJar):
    """Stateless cookie jar preventing shared client cookies across proxied callers."""

    def set_cookie(self, cookie: Cookie) -> None:
        del cookie

    def extract_cookies(self, response: object, request: object) -> None:
        del response, request

    def add_cookie_header(self, request: object) -> None:
        del request


def _build_site_routes(service_prefix: str) -> dict[str, re.Pattern[str]]:
    svc = re.escape(service_prefix.rstrip("/"))
    return {
        "wdk_stateless_get": re.compile(
            rf"^{svc}/record-types(?:/[^/]+(?:/searches(?:/[^/]+)?)?)?$"
        ),
        "wdk_stateless_post": re.compile(
            rf"^{svc}/record-types/[^/]+/(?:records|searches/[^/]+/(?:param-values|reports/[^/]+|columns/[^/]+/reports/[^/]+))$"
        ),
        "create_step": re.compile(rf"^{svc}/users/[^/]+/steps$"),
        "update_step_config": re.compile(
            rf"^{svc}/users/[^/]+/steps/(\d+)/search-config$"
        ),
        "create_strategy": re.compile(rf"^{svc}/users/[^/]+/strategies$"),
        "update_strategy_tree": re.compile(
            rf"^{svc}/users/[^/]+/strategies/\d+/step-tree$"
        ),
        "get_strategy": re.compile(rf"^{svc}/users/[^/]+/strategies/\d+$"),
        "step_report": re.compile(
            rf"^{svc}/users/[^/]+/steps/(\d+)/(?:columns/([^/]+)/)?reports/([^/]+)$"
        ),
        "create_analysis": re.compile(rf"^{svc}/users/[^/]+/steps/(\d+)/analyses$"),
        "analysis_run": re.compile(
            rf"^{svc}/users/[^/]+/steps/(\d+)/analyses/(\d+)/result$"
        ),
        "analysis_status": re.compile(
            rf"^{svc}/users/[^/]+/steps/(\d+)/analyses/(\d+)/result/status$"
        ),
    }


def _stateless_cache_key(
    namespace: str,
    method: str,
    path: str,
    query: str,
    accept: str,
    canonical_body: bytes,
) -> str:
    return sha256_key(
        namespace,
        method,
        path,
        _sorted_query(query),
        accept,
        canonical_body,
    )


def _cached_http_response(cached: CachedResponse) -> Response:
    return Response(
        content=cached.body,
        status_code=cached.status_code,
        media_type=cached.content_type.split(";")[0].strip(),
    )


def _as_obj(value: JsonValue | None) -> dict[str, JsonValue] | None:
    if value is None:
        return None
    try:
        return _JSON_OBJECT_ADAPTER.validate_python(value)
    except ValidationError:
        return None


class _SiteProxyHandler:
    """Request handler implementing semantic WDK/EDA caching for one VEuPathDB site."""

    def __init__(self, target: ProxyTarget, services: ProxyServices) -> None:
        self.site_id = target.site_id
        self.upstream_origin = target.upstream_origin
        self.service_prefix = target.service_prefix.rstrip("/")
        self.upstream = target.upstream_client
        self.cache = services.cache
        self.tracker = services.tracker
        self.stats = services.stats
        self.routes = _build_site_routes(self.service_prefix)
        self._build: str | None = None
        self._build_lock = asyncio.Lock()
        self._eda_job_to_key: dict[str, str] = {}

    async def _site_build(self, headers: Sequence[tuple[str, str]]) -> str:
        if self._build is not None:
            return self._build
        async with self._build_lock:
            if self._build is not None:
                return self._build
            resp = await self.upstream.get(self.service_prefix or "/", headers=headers)
            if resp.status_code == _HTTP_OK:
                parsed = _parse_json_body(resp.content)
                if parsed is not None:
                    self._build = _BuildNumber.model_validate(parsed).buildNumber
                    return self._build
            return "unknown"

    async def _forward(self, request: Request, body: bytes) -> httpx.Response:
        target = request.url.path
        if request.url.query:
            target = f"{target}?{request.url.query}"
        return await self.upstream.request(
            request.method,
            target,
            headers=_filtered_request_headers(request.headers.items()),
            content=body,
        )

    def _store_if_cacheable(
        self,
        build: str,
        cache_key: str,
        resp: httpx.Response,
        *,
        check_delayed: bool = True,
    ) -> None:
        if resp.status_code != _HTTP_OK:
            return
        parsed = _parse_json_body(resp.content) if check_delayed else None
        if check_delayed and parsed is not None and is_delayed_result(parsed):
            return
        content_type = resp.headers.get("content-type", "application/json")
        self.cache.put(
            self.site_id,
            build,
            cache_key,
            CachedResponse(
                status_code=resp.status_code,
                content_type=content_type,
                body=resp.content,
            ),
        )

    async def _serve_cached(
        self,
        request: Request,
        body: bytes,
        cache_key: str,
        *,
        check_delayed: bool = True,
    ) -> Response:
        build = await self._site_build(
            _filtered_request_headers(request.headers.items())
        )
        hit = self.cache.get(self.site_id, build, cache_key)
        if hit is not None:
            self.stats.hits += 1
            return _cached_http_response(hit)
        self.stats.misses += 1
        resp = await self._forward(request, body)
        self._store_if_cacheable(build, cache_key, resp, check_delayed=check_delayed)
        return _response_from_upstream(resp, self.upstream_origin)

    def _track_mutation(
        self,
        method: str,
        path: str,
        req_body: JsonValue | None,
        resp: httpx.Response,
    ) -> None:
        if resp.status_code not in (_HTTP_OK, _HTTP_NO_CONTENT):
            return
        req_obj = _as_obj(req_body)
        resp_parsed = _parse_json_body(resp.content) if resp.content else None
        resp_obj = _as_obj(resp_parsed)

        if (
            method == "POST"
            and self.routes["create_step"].match(path)
            and req_obj is not None
            and resp_obj is not None
        ):
            step_id = _StepCreated.model_validate(resp_obj).id
            search_name = str(req_obj.get("searchName", ""))
            search_cfg = _as_obj(req_obj.get("searchConfig")) or {}
            self.tracker.record_step(self.site_id, step_id, search_name, search_cfg)
            return

        if (
            method == "PUT"
            and (m := self.routes["update_step_config"].match(path))
            and req_obj is not None
        ):
            self.tracker.update_step_config(self.site_id, int(m.group(1)), req_obj)
            return

        if (
            method in ("POST", "PUT")
            and (
                self.routes["create_strategy"].match(path)
                or self.routes["update_strategy_tree"].match(path)
            )
            and req_obj is not None
        ):
            tree_obj = _as_obj(req_obj.get("stepTree"))
            if tree_obj is not None:
                self.tracker.record_step_tree(self.site_id, tree_obj)
            return

        if (
            method == "GET"
            and self.routes["get_strategy"].match(path)
            and resp_obj is not None
        ):
            self.tracker.hydrate_strategy(self.site_id, resp_obj)
            return

        if (
            method == "POST"
            and (m := self.routes["create_analysis"].match(path))
            and resp_obj is not None
        ):
            created = _AnalysisCreated.model_validate(resp_obj)
            self.tracker.record_analysis(
                self.site_id,
                int(m.group(1)),
                created.analysisId,
                {
                    "analysisName": created.analysisName
                    or (req_obj or {}).get("analysisName", ""),
                    "parameters": created.parameters
                    or (req_obj or {}).get("parameters", {}),
                },
            )

    def _is_stateless_cacheable(self, method: str, path: str) -> bool:
        if path.startswith("/site-search") and method in ("GET", "POST"):
            return True
        if method == "GET" and (
            self.routes["wdk_stateless_get"].match(path)
            or _EDA_CACHEABLE_GET.match(path)
        ):
            return True
        return method == "POST" and bool(
            self.routes["wdk_stateless_post"].match(path)
            or _EDA_CACHEABLE_POST.match(path)
        )

    async def _try_analysis(self, request: Request, body: bytes) -> Response | None:
        method = request.method
        path = request.url.path
        if m := self.routes["analysis_run"].match(path):
            akey = self.tracker.analysis_key(
                self.site_id, int(m.group(1)), int(m.group(2))
            )
            if akey is None:
                return None
            if method == "GET":
                return await self._serve_cached(
                    request, body, akey, check_delayed=False
                )
            if method == "POST":
                build = await self._site_build(
                    _filtered_request_headers(request.headers.items())
                )
                if self.cache.get(self.site_id, build, akey) is not None:
                    self.stats.hits += 1
                    return Response(status_code=_HTTP_NO_CONTENT)
                self.stats.misses += 1
                resp = await self._forward(request, body)
                return _response_from_upstream(resp, self.upstream_origin)

        if method == "GET" and (m := self.routes["analysis_status"].match(path)):
            akey = self.tracker.analysis_key(
                self.site_id, int(m.group(1)), int(m.group(2))
            )
            if akey is not None:
                build = await self._site_build(
                    _filtered_request_headers(request.headers.items())
                )
                if self.cache.get(self.site_id, build, akey) is not None:
                    self.stats.hits += 1
                    return Response(
                        content=b'{"status":"COMPLETE"}',
                        status_code=_HTTP_OK,
                        media_type="application/json",
                    )
        return None

    async def _try_stateful_wdk(
        self,
        request: Request,
        body: bytes,
        accept: str,
        canonical_req: bytes,
    ) -> Response | None:
        if request.method == "POST" and (
            m := self.routes["step_report"].match(request.url.path)
        ):
            tree_hash = self.tracker.step_tree_hash(self.site_id, int(m.group(1)))
            if tree_hash is not None:
                key = sha256_key(
                    "step-report",
                    m.group(2) or "",
                    m.group(3),
                    tree_hash,
                    accept,
                    canonical_req,
                )
                return await self._serve_cached(request, body, key)
        return await self._try_analysis(request, body)

    async def _try_eda_compute(
        self,
        request: Request,
        body: bytes,
        canonical_req: bytes,
    ) -> Response | None:
        method = request.method
        path = request.url.path
        if method == "POST" and (m := _EDA_COMPUTE_SUBMIT.match(path)):
            ekey = sha256_key("eda-compute", m.group(1), canonical_req)
            build = await self._site_build(
                _filtered_request_headers(request.headers.items())
            )
            hit = self.cache.get(self.site_id, build, ekey)
            if hit is not None:
                self.stats.hits += 1
                return _cached_http_response(hit)
            self.stats.misses += 1
            resp = await self._forward(request, body)
            if (
                resp.status_code == _HTTP_OK
                and (ep := _parse_json_body(resp.content)) is not None
            ):
                job = _EdaJobState.model_validate(ep)
                self._eda_job_to_key[job.jobID] = ekey
                if job.status == "complete":
                    self._store_if_cacheable(build, ekey, resp, check_delayed=False)
            return _response_from_upstream(resp, self.upstream_origin)

        if method == "GET" and (m := _EDA_JOB_STATUS.match(path)):
            jkey = self._eda_job_to_key.get(m.group(1))
            if jkey is None:
                return None
            build = await self._site_build(
                _filtered_request_headers(request.headers.items())
            )
            resp = await self._forward(request, body)
            if (
                resp.status_code == _HTTP_OK
                and (jp := _parse_json_body(resp.content)) is not None
                and _EdaJobState.model_validate(jp).status == "complete"
            ):
                self._store_if_cacheable(build, jkey, resp, check_delayed=False)
            return _response_from_upstream(resp, self.upstream_origin)
        return None

    async def handle(self, request: Request) -> Response:
        body = await request.body()
        method = request.method
        path = request.url.path
        accept = request.headers.get("accept", "application/json")
        req_parsed = _parse_json_body(body)
        canonical_req = _canonical_body_bytes(body, req_parsed)

        if self._is_stateless_cacheable(method, path):
            ns = (
                "site-search"
                if path.startswith("/site-search")
                else ("eda" if path.startswith("/eda/") else "wdk")
            )
            key = _stateless_cache_key(
                ns, method, path, request.url.query, accept, canonical_req
            )
            return await self._serve_cached(
                request, body, key, check_delayed=(ns == "wdk")
            )

        if (
            handled := await self._try_stateful_wdk(
                request, body, accept, canonical_req
            )
        ) is not None:
            return handled
        if (
            handled := await self._try_eda_compute(request, body, canonical_req)
        ) is not None:
            return handled

        self.stats.bypassed += 1
        resp = await self._forward(request, body)
        self._track_mutation(method, path, req_parsed, resp)
        return _response_from_upstream(resp, self.upstream_origin)


def build_site_proxy_app(target: ProxyTarget, services: ProxyServices) -> Starlette:
    """Create the ASGI Starlette app wrapping one VEuPathDB site."""
    handler = _SiteProxyHandler(target, services)
    return Starlette(
        routes=[
            Route("/", handler.handle, methods=_HTTP_METHODS),
            Route("/{path:path}", handler.handle, methods=_HTTP_METHODS),
        ]
    )


def _bind_ephemeral_socket(host: str) -> tuple[socket.socket, int]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, 0))
    sock.listen(128)
    sock.settimeout(0.0)
    port = int(sock.getsockname()[1])
    return sock, port


def _write_proxy_sites_file(
    config: SitesConfig,
    site_ports: dict[str, int],
    *,
    advertise_host: str,
    destination: Path,
) -> None:
    rewritten: dict[str, SiteConfig] = {}
    for site_id, site in config.sites.items():
        parsed = urlsplit(site.base_url)
        proxied_url = f"http://{advertise_host}:{site_ports[site_id]}{parsed.path}"
        rewritten[site_id] = site.model_copy(update={"base_url": proxied_url})
    dumped = config.model_copy(update={"sites": rewritten}).model_dump(mode="json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(yaml.safe_dump(dumped, sort_keys=False))


class _ReadyServer(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, ready: asyncio.Event) -> None:
        super().__init__(config)
        self._ready = ready

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        self._ready.set()


class WdkCacheProxy:
    """Async context manager running local semantic-cache proxy servers per site."""

    def __init__(
        self,
        sites_path: Path,
        cache_path: Path,
        *,
        bind_host: str = "127.0.0.1",
        advertise_host: str = "127.0.0.1",
        out_sites_path: Path | None = None,
    ) -> None:
        self._source_sites = sites_path
        self._cache_path = cache_path
        self._bind_host = bind_host
        self._advertise_host = advertise_host
        self._out_sites_path = out_sites_path
        self._temp_dir: tempfile.TemporaryDirectory[str] | None = None
        self._cache: SemanticWdkCache | None = None
        self._stats = MutableCacheStats()
        self._servers: list[uvicorn.Server] = []
        self._tasks: list[asyncio.Task[None]] = []
        self._sockets: list[socket.socket] = []
        self._upstreams: list[httpx.AsyncClient] = []
        self.sites_file = out_sites_path or Path()
        self.upstream_hosts: dict[str, str] = {}

    @property
    def stats(self) -> CacheStats:
        """Current hit/miss/bypass counts across all proxied sites."""
        return self._stats.snapshot()

    async def __aenter__(self) -> WdkCacheProxy:
        config = load_sites_config(str(self._source_sites))
        cache = SemanticWdkCache(self._cache_path)
        self._cache = cache
        services = ProxyServices(
            cache=cache,
            tracker=CanonicalTreeTracker(),
            stats=self._stats,
        )
        site_ports: dict[str, int] = {}
        ready_events: list[asyncio.Event] = []

        for site_id, site in config.sites.items():
            parsed = urlsplit(site.base_url)
            self.upstream_hosts[site_id] = parsed.hostname or site_id
            upstream_origin = f"{parsed.scheme}://{parsed.netloc}"
            upstream_client = httpx.AsyncClient(
                base_url=upstream_origin,
                timeout=httpx.Timeout(120.0),
                follow_redirects=False,
                cookies=_NoOpCookieJar(),
            )
            self._upstreams.append(upstream_client)
            app = build_site_proxy_app(
                ProxyTarget(
                    site_id=site_id,
                    upstream_origin=upstream_origin,
                    service_prefix=parsed.path,
                    upstream_client=upstream_client,
                ),
                services,
            )
            sock, port = _bind_ephemeral_socket(self._bind_host)
            site_ports[site_id] = port
            self._sockets.append(sock)
            ready = asyncio.Event()
            ready_events.append(ready)
            server = _ReadyServer(
                uvicorn.Config(
                    app, host=self._bind_host, port=port, log_level="warning"
                ),
                ready,
            )
            self._servers.append(server)
            self._tasks.append(asyncio.create_task(server.serve(sockets=[sock])))

        await asyncio.gather(*(event.wait() for event in ready_events))

        if self._out_sites_path is None:
            self._temp_dir = tempfile.TemporaryDirectory(prefix="wdk_cache_sites_")
            self.sites_file = Path(self._temp_dir.name) / "sites.yml"
        else:
            self.sites_file = self._out_sites_path
        _write_proxy_sites_file(
            config,
            site_ports,
            advertise_host=self._advertise_host,
            destination=self.sites_file,
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        del exc_type, exc_val, exc_tb
        for server in self._servers:
            server.should_exit = True
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        for sock in self._sockets:
            with suppress(OSError):
                sock.close()
        for client in self._upstreams:
            await client.aclose()
        if self._cache is not None:
            self._cache.close()
        if self._temp_dir is not None:
            self._temp_dir.cleanup()


__all__ = [
    "MutableCacheStats",
    "ProxyServices",
    "ProxyTarget",
    "WdkCacheProxy",
    "build_site_proxy_app",
]
