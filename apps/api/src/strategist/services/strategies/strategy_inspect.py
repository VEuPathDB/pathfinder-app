"""Read-only strategy inspection and signature cloning via WDK's StrategyService."""

from __future__ import annotations

import re

from assistant_core.platform.logging import get_logger
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import BaseModel, ConfigDict
from veupathdb.domain.parameters import (
    HeldValue,
    InputDatasetValue,
    MultiPickValue,
    NumberValue,
    SinglePickValue,
    StringValue,
)
from veupathdb.domain.strategy import StrategyStepNode, clone_with_fresh_ids, walk
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import fetch_current_user, get_strategy_api
from veupathdb_mcp.wdk import build_snapshot_from_wdk, canonicalize_synced_parameters

from strategist.platform.errors import ErrorCode, NotFoundError
from strategist.services.strategies.insert_saved import (
    ClonedSavedStrategy,
    clone_saved_strategy,
)

logger = get_logger(__name__)

_SIGNATURE_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


class _CreatedStrategyId(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int


class InspectedStep(CamelModel):
    """One step of a strategy inspected read-only."""

    model_config = ConfigDict(frozen=True)

    step_id: str
    kind: str
    display_name: str
    search_name: str | None = None
    operator: str | None = None
    parameters: dict[str, str]


class InspectedStrategy(CamelModel):
    """Read-only view of a strategy's step tree on a site."""

    model_config = ConfigDict(frozen=True)

    site_id: str
    wdk_strategy_id: int
    name: str
    record_type: str
    step_count: int
    steps: list[InspectedStep]


def _normalize_signature(raw: str) -> str:
    cleaned = raw.strip()
    if "/strategies/import/" in cleaned:
        cleaned = cleaned.rsplit("/strategies/import/", maxsplit=1)[1]
        cleaned = cleaned.split("?", maxsplit=1)[0].split("#", maxsplit=1)[0].strip("/")
    if not _SIGNATURE_RE.match(cleaned):
        msg = (
            f"Invalid strategy import signature {raw!r}. Pass the hex/token segment "
            "after /workspace/strategies/import/."
        )
        raise NotFoundError(
            code=ErrorCode.STRATEGY_NOT_FOUND,
            title="invalid strategy signature",
            detail=msg,
        )
    return cleaned


async def clone_strategy_by_signature(
    site_id: str, import_signature: str
) -> ClonedSavedStrategy:
    """Resolve a WDK import signature into a cloned step tree without keeping a copy."""
    signature = _normalize_signature(import_signature)
    user = await fetch_current_user(site_id)
    if user is None:
        raise NotFoundError(
            code=ErrorCode.STRATEGY_NOT_FOUND,
            title="strategy signature unavailable",
            detail=f"Sign in to {site_id} to read shared strategy {signature}.",
        )
    api = get_strategy_api(site_id)
    temp_id: int | None = None
    try:
        raw_created = await api.client.post(
            f"/users/{user.id}/strategies",
            json={"sourceStrategySignature": signature},
            idempotent=False,
        )
        temp_id = _CreatedStrategyId.model_validate(raw_created).id
        loaded = await api.get_strategy(temp_id, fresh=True)
        saved_ast, wire_by_step_id = build_snapshot_from_wdk(loaded)
        await canonicalize_synced_parameters(saved_ast, api, wire_by_step_id)
        return ClonedSavedStrategy(
            root=clone_with_fresh_ids(saved_ast.root),
            name=loaded.name or f"Shared strategy {signature}",
            record_type=saved_ast.record_type,
            wdk_strategy_id=temp_id,
        )
    except VEuPathDBError as exc:
        raise NotFoundError(
            code=ErrorCode.STRATEGY_NOT_FOUND,
            title="shared strategy not found",
            detail=f"could not read shared strategy {signature} on {site_id}: {exc}",
        ) from exc
    finally:
        if temp_id is not None:
            try:
                await api.delete_strategy(temp_id)
            except VEuPathDBError as exc:
                logger.warning(
                    "temp signature strategy cleanup failed",
                    site_id=site_id,
                    wdk_strategy_id=temp_id,
                    error=str(exc),
                )


def _step_kind(node: StrategyStepNode) -> str:
    if node.operator is not None:
        return "combine"
    if node.primary_input is not None:
        return "transform"
    return "search"


def _format_step_params(step: StrategyStepNode) -> dict[str, str]:
    shown: dict[str, str] = {}
    for key, val in (step.parameters or {}).items():
        if key == "eda_analysis_spec":
            continue
        match val:
            case StringValue(value=v) | NumberValue(value=v) | SinglePickValue(value=v):
                shown[key] = str(v)
            case MultiPickValue(values=vals):
                shown[key] = ", ".join(vals)
            case HeldValue(wire=wire):
                shown[key] = wire
            case InputDatasetValue(dataset_id=ds):
                shown[key] = ds
            case _:
                shown[key] = str(val)
    return shown


async def inspect_strategy(
    site_id: str,
    *,
    wdk_strategy_id: int | None = None,
    import_signature: str | None = None,
) -> InspectedStrategy:
    """Read a strategy's step tree without importing or mutating the active strategy."""
    if import_signature is not None:
        cloned = await clone_strategy_by_signature(site_id, import_signature)
    elif wdk_strategy_id is not None:
        cloned = await clone_saved_strategy(site_id, wdk_strategy_id)
    else:
        msg = "Pass either wdk_strategy_id or import_signature."
        raise ValueError(msg)
    nodes = list(walk(cloned.root))
    steps = [
        InspectedStep(
            step_id=node.id,
            kind=_step_kind(node),
            display_name=node.display_name or node.search_name or "",
            search_name=node.search_name or None,
            operator=str(node.operator) if node.operator is not None else None,
            parameters=_format_step_params(node),
        )
        for node in nodes
    ]
    return InspectedStrategy(
        site_id=site_id,
        wdk_strategy_id=cloned.wdk_strategy_id,
        name=cloned.name,
        record_type=cloned.record_type,
        step_count=len(steps),
        steps=steps,
    )
