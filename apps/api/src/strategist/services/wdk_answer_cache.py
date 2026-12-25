"""Build-keyed production cache for anonymous WDK answers and site summaries."""

from __future__ import annotations

import gzip
import hashlib
import json
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Final

from assistant_core.platform.db import DBSessionFactory
from assistant_core.platform.logging import get_logger
from assistant_core.platform.types import JSONObject
from cachetools import LRUCache
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from veupathdb.domain.parameters import InputDatasetValue, ParamValue
from veupathdb.errors import VEuPathDBError

from strategist.persistence.repositories.wdk_answer_cache import (
    MAX_CACHED_PAYLOAD_BYTES,
    get_cached_wdk_answer,
    prune_wdk_answer_cache,
    put_cached_wdk_answer,
)
from strategist.services.wdk_build import site_build

logger = get_logger(__name__)

_BUILD_TTL_SECONDS: Final[float] = 600.0
_LRU_MAX_ENTRIES: Final[int] = 512
_GZIP_LEVEL: Final[int] = 5
_UNCACHEABLE_SEARCHES: Final[frozenset[str]] = frozenset(
    {
        "GeneByLocusTag",
        "GroupsByNameList",
        "GenesByEdaVizWithCompute",
        "GenesByEdaSubset",
    }
)

_session_holder: dict[str, DBSessionFactory | None] = {"factory": None}
_build_cache: dict[str, tuple[str, float]] = {}
_pruned_builds: dict[str, str] = {}
_memory_lru: LRUCache[tuple[str, str, str], bytes] = LRUCache(maxsize=_LRU_MAX_ENTRIES)


def use_wdk_cache_session_factory(factory: DBSessionFactory | None) -> None:
    """Bind the process database session factory used by the WDK answer cache."""
    _session_holder["factory"] = factory


def is_wdk_cache_configured() -> bool:
    """Return True when a database session factory backs the WDK answer cache."""
    return _session_holder["factory"] is not None


def clear_wdk_answer_cache() -> None:
    """Clear in-process build numbers, prune markers, and LRU entries."""
    _build_cache.clear()
    _pruned_builds.clear()
    _memory_lru.clear()


def cache_key_for(schema_version: str, kind: str, payload: Mapping[str, object]) -> str:
    """Compute a deterministic SHA-256 hex digest for a canonical request payload."""
    canonical = json.dumps(
        {"v": schema_version, "kind": kind, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def is_cacheable_search(search_name: str, parameters: Mapping[str, ParamValue]) -> bool:
    """True only for anonymous, user-independent catalog searches."""
    if search_name in _UNCACHEABLE_SEARCHES:
        return False
    for name, value in parameters.items():
        lowered = name.lower()
        if lowered.startswith("ds_") or "dataset_id" in lowered:
            return False
        if isinstance(value, InputDatasetValue):
            return False
    return True


async def _site_build_cached(site_id: str) -> str | None:
    now = time.monotonic()
    cached = _build_cache.get(site_id)
    if cached is not None and (now - cached[1]) < _BUILD_TTL_SECONDS:
        return cached[0]
    try:
        build = await site_build(site_id)
    except (VEuPathDBError, OSError, TimeoutError, ValueError) as exc:
        logger.warning(
            "wdk answer cache build lookup failed",
            site_id=site_id,
            error_class=type(exc).__name__,
        )
        return None
    _build_cache[site_id] = (build, now)
    return build


async def _load_compressed(
    site_id: str, build_number: str, cache_key: str
) -> bytes | None:
    lru_key = (site_id, build_number, cache_key)
    in_memory = _memory_lru.get(lru_key)
    if in_memory is not None:
        return in_memory
    factory = _session_holder["factory"]
    if factory is None:
        return None
    try:
        async with factory() as session:
            payload_gz = await get_cached_wdk_answer(
                session,
                site_id=site_id,
                build_number=build_number,
                cache_key=cache_key,
            )
            await session.commit()
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        logger.warning(
            "wdk answer cache read failed",
            site_id=site_id,
            error_class=type(exc).__name__,
        )
        return None
    if payload_gz is not None:
        _memory_lru[lru_key] = payload_gz
    return payload_gz


async def _store_compressed(
    site_id: str,
    build_number: str,
    cache_key: str,
    kind: str,
    payload_gz: bytes,
) -> bool:
    if len(payload_gz) > MAX_CACHED_PAYLOAD_BYTES:
        return False
    factory = _session_holder["factory"]
    if factory is None:
        return False
    _memory_lru[(site_id, build_number, cache_key)] = payload_gz
    try:
        async with factory() as session:
            stored = await put_cached_wdk_answer(
                session,
                site_id=site_id,
                build_number=build_number,
                cache_key=cache_key,
                kind=kind,
                payload_gz=payload_gz,
            )
            if _pruned_builds.get(site_id) != build_number:
                await prune_wdk_answer_cache(
                    session,
                    site_id=site_id,
                    current_build=build_number,
                )
                _pruned_builds[site_id] = build_number
            await session.commit()
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        logger.warning(
            "wdk answer cache write failed",
            site_id=site_id,
            error_class=type(exc).__name__,
        )
        return False
    return stored


async def read_cached_bytes(
    *,
    site_id: str,
    kind: str,
    key_payload: Mapping[str, object],
    schema_version: str = "v1",
) -> bytes | None:
    """Read raw decompressed bytes from the build-keyed cache, or None on miss."""
    if _session_holder["factory"] is None:
        return None
    build_number = await _site_build_cached(site_id)
    if build_number is None:
        return None
    key = cache_key_for(schema_version, kind, key_payload)
    payload_gz = await _load_compressed(site_id, build_number, key)
    if payload_gz is None:
        return None
    try:
        return gzip.decompress(payload_gz)
    except OSError, EOFError:
        logger.warning(
            "wdk answer cache entry failed decompression",
            site_id=site_id,
            kind=kind,
        )
        return None


async def write_cached_bytes(
    *,
    site_id: str,
    kind: str,
    key_payload: Mapping[str, object],
    data: bytes,
    schema_version: str = "v1",
) -> bool:
    """Compress and write raw bytes to the build-keyed cache when configured."""
    if _session_holder["factory"] is None:
        return False
    build_number = await _site_build_cached(site_id)
    if build_number is None:
        return False
    key = cache_key_for(schema_version, kind, key_payload)
    payload_gz = gzip.compress(data, compresslevel=_GZIP_LEVEL)
    return await _store_compressed(site_id, build_number, key, kind, payload_gz)


async def read_or_compute_cached[T: BaseModel](
    *,
    site_id: str,
    kind: str,
    key_payload: JSONObject,
    model_type: type[T],
    compute: Callable[[], Awaitable[T]],
    schema_version: str = "v1",
) -> T:
    """Return a validated model from cache, or compute and persist it on miss."""
    if _session_holder["factory"] is None:
        return await compute()
    raw = await read_cached_bytes(
        site_id=site_id,
        kind=kind,
        key_payload=key_payload,
        schema_version=schema_version,
    )
    if raw is not None:
        try:
            return model_type.model_validate_json(raw)
        except ValidationError, ValueError:
            logger.warning(
                "wdk answer cache entry failed validation",
                site_id=site_id,
                kind=kind,
            )
    computed = await compute()
    await write_cached_bytes(
        site_id=site_id,
        kind=kind,
        key_payload=key_payload,
        data=computed.model_dump_json().encode("utf-8"),
        schema_version=schema_version,
    )
    return computed


__all__ = [
    "cache_key_for",
    "clear_wdk_answer_cache",
    "is_cacheable_search",
    "is_wdk_cache_configured",
    "read_cached_bytes",
    "read_or_compute_cached",
    "use_wdk_cache_session_factory",
    "write_cached_bytes",
]
