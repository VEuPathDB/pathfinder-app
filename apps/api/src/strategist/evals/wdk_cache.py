"""Semantic read-through SQLite cache and canonical WDK step-tree hasher."""

from __future__ import annotations

import datetime
import gzip
import hashlib
import json
import sqlite3
import threading
from pathlib import Path

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

_JSON_OBJECT_ADAPTER: TypeAdapter[dict[str, JsonValue]] = TypeAdapter(
    dict[str, JsonValue]
)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS cache_entries (
    site_id TEXT NOT NULL,
    build TEXT NOT NULL,
    cache_key TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    content_type TEXT NOT NULL,
    body_gz BLOB NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (site_id, build, cache_key)
)
"""


def canonical_json_bytes(value: JsonValue) -> bytes:
    """Serialize *value* deterministically with sorted keys and no whitespace."""
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha256_key(*parts: str | bytes) -> str:
    """Hash length-delimited *parts* so boundaries between parts never collide."""
    digest = hashlib.sha256()
    for part in parts:
        raw = part if isinstance(part, bytes) else part.encode("utf-8")
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
    return digest.hexdigest()


class CachedResponse(BaseModel):
    """Cached HTTP response payload stored in SQLite."""

    model_config = ConfigDict(frozen=True)

    status_code: int
    content_type: str
    body: bytes


class CacheStats(BaseModel):
    """Counters for a cache proxy session."""

    model_config = ConfigDict(frozen=True)

    hits: int = 0
    misses: int = 0
    bypassed: int = 0


class _StepDef(BaseModel):
    model_config = ConfigDict(frozen=True)

    search_name: str
    parameters: dict[str, JsonValue]


class _AnalysisDef(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_id: int
    analysis_name: str
    parameters: dict[str, JsonValue]


class _WireStepTree(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    stepId: int
    primaryInput: _WireStepTree | None = None
    secondaryInput: _WireStepTree | None = None


class _WireStrategyStep(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    searchName: str
    searchConfig: dict[str, JsonValue] = {}


class _WireStrategyPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    stepTree: _WireStepTree
    steps: dict[str, _WireStrategyStep] = {}


class SemanticWdkCache:
    """Thread-safe SQLite store holding gzip-compressed responses by build and key."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.execute(_SCHEMA)
        self._conn.commit()

    def get(self, site_id: str, build: str, cache_key: str) -> CachedResponse | None:
        """Read a cached response if present."""
        with self._lock:
            row = self._conn.execute(
                "SELECT status_code, content_type, body_gz FROM cache_entries "
                "WHERE site_id = ? AND build = ? AND cache_key = ?",
                (site_id, build, cache_key),
            ).fetchone()
        if row is None:
            return None
        status_code, content_type, body_gz = row
        return CachedResponse(
            status_code=int(status_code),
            content_type=str(content_type),
            body=gzip.decompress(bytes(body_gz)),
        )

    def put(
        self,
        site_id: str,
        build: str,
        cache_key: str,
        response: CachedResponse,
    ) -> None:
        """Write or overwrite a cached response."""
        now = datetime.datetime.now(tz=datetime.UTC).isoformat(timespec="seconds")
        body_gz = gzip.compress(response.body, compresslevel=6)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO cache_entries "
                "(site_id, build, cache_key, status_code, content_type, body_gz, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    site_id,
                    build,
                    cache_key,
                    response.status_code,
                    response.content_type,
                    body_gz,
                    now,
                ),
            )
            self._conn.commit()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            self._conn.close()


def _extract_parameters(search_config: dict[str, JsonValue]) -> dict[str, JsonValue]:
    raw_params = search_config.get("parameters", {})
    try:
        return _JSON_OBJECT_ADAPTER.validate_python(raw_params)
    except ValidationError:
        return {}


class CanonicalTreeTracker:
    """Tracks live session step/strategy/analysis mutations to produce stable hashes."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._steps: dict[tuple[str, int], _StepDef] = {}
        self._tree_hashes: dict[tuple[str, int], str] = {}
        self._analyses: dict[tuple[str, int, int], _AnalysisDef] = {}

    def record_step(
        self,
        site_id: str,
        step_id: int,
        search_name: str,
        search_config: dict[str, JsonValue],
    ) -> None:
        """Register a newly created WDK step definition."""
        params = _extract_parameters(search_config)
        with self._lock:
            self._steps[(site_id, step_id)] = _StepDef(
                search_name=search_name,
                parameters=params,
            )
            self._tree_hashes.pop((site_id, step_id), None)

    def update_step_config(
        self,
        site_id: str,
        step_id: int,
        search_config: dict[str, JsonValue],
    ) -> None:
        """Update an existing step's parameters and invalidate wired tree hashes."""
        params = _extract_parameters(search_config)
        with self._lock:
            existing = self._steps.get((site_id, step_id))
            if existing is not None:
                self._steps[(site_id, step_id)] = _StepDef(
                    search_name=existing.search_name,
                    parameters=params,
                )
            stale_keys = [key for key in self._tree_hashes if key[0] == site_id]
            for key in stale_keys:
                del self._tree_hashes[key]

    def record_step_tree(self, site_id: str, step_tree: dict[str, JsonValue]) -> None:
        """Compute canonical subtree hashes for every node in *step_tree*."""
        parsed = _WireStepTree.model_validate(step_tree)
        with self._lock:
            self._hash_node(site_id, parsed)

    def hydrate_strategy(
        self, site_id: str, strategy_payload: dict[str, JsonValue]
    ) -> None:
        """Populate step definitions and subtree hashes from ``GET /strategies/{id}``."""
        parsed = _WireStrategyPayload.model_validate(strategy_payload)
        with self._lock:
            for step in parsed.steps.values():
                self._steps[(site_id, step.id)] = _StepDef(
                    search_name=step.searchName,
                    parameters=_extract_parameters(step.searchConfig),
                )
            self._hash_node(site_id, parsed.stepTree)

    def _hash_node(self, site_id: str, node: _WireStepTree) -> str | None:
        primary_hash = (
            self._hash_node(site_id, node.primaryInput)
            if node.primaryInput is not None
            else None
        )
        secondary_hash = (
            self._hash_node(site_id, node.secondaryInput)
            if node.secondaryInput is not None
            else None
        )
        step_def = self._steps.get((site_id, node.stepId))
        if step_def is None:
            return None
        if node.primaryInput is not None and primary_hash is None:
            return None
        if node.secondaryInput is not None and secondary_hash is None:
            return None

        child_ids: set[str] = set()
        if node.primaryInput is not None:
            child_ids.add(str(node.primaryInput.stepId))
        if node.secondaryInput is not None:
            child_ids.add(str(node.secondaryInput.stepId))
        has_inputs = bool(child_ids)

        normalized_params: dict[str, JsonValue] = {}
        for k, v in step_def.parameters.items():
            if has_inputs and (v == "" or v in child_ids):
                normalized_params[k] = "<INPUT>"
            else:
                normalized_params[k] = v

        canonical_payload: dict[str, JsonValue] = {
            "searchName": step_def.search_name,
            "parameters": normalized_params,
            "primary": primary_hash,
            "secondary": secondary_hash,
        }
        digest = sha256_key("step-tree", canonical_json_bytes(canonical_payload))
        self._tree_hashes[(site_id, node.stepId)] = digest
        return digest

    def step_tree_hash(self, site_id: str, step_id: int) -> str | None:
        """Return canonical hash for *step_id*, falling back to its unwired leaf hash."""
        with self._lock:
            wired = self._tree_hashes.get((site_id, step_id))
            if wired is not None:
                return wired
            leaf = self._steps.get((site_id, step_id))
            if leaf is None:
                return None
            payload: dict[str, JsonValue] = {
                "searchName": leaf.search_name,
                "parameters": leaf.parameters,
                "primary": None,
                "secondary": None,
            }
            return sha256_key("step-tree", canonical_json_bytes(payload))

    def record_analysis(
        self,
        site_id: str,
        step_id: int,
        analysis_id: int,
        analysis_payload: dict[str, JsonValue],
    ) -> None:
        """Register a step analysis instance under *step_id*."""
        analysis_name = str(analysis_payload.get("analysisName", ""))
        params = _extract_parameters(analysis_payload)
        with self._lock:
            self._analyses[(site_id, step_id, analysis_id)] = _AnalysisDef(
                step_id=step_id,
                analysis_name=analysis_name,
                parameters=params,
            )

    def analysis_key(self, site_id: str, step_id: int, analysis_id: int) -> str | None:
        """Return canonical cache key for an analysis instance, or None if untracked."""
        tree_hash = self.step_tree_hash(site_id, step_id)
        if tree_hash is None:
            return None
        with self._lock:
            analysis = self._analyses.get((site_id, step_id, analysis_id))
        if analysis is None:
            return None
        payload: dict[str, JsonValue] = {
            "tree": tree_hash,
            "analysisName": analysis.analysis_name,
            "parameters": analysis.parameters,
        }
        return sha256_key("wdk-analysis", canonical_json_bytes(payload))


__all__ = [
    "CacheStats",
    "CachedResponse",
    "CanonicalTreeTracker",
    "SemanticWdkCache",
    "canonical_json_bytes",
    "sha256_key",
]
