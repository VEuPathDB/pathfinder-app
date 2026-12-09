"""Baseline policies (do-nothing, single-search, no-tools) for benchmark comparison."""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

import structlog
from pydantic_ai import Agent
from pydantic_ai.models import infer_model
from veupathdb.domain.search import SearchContext
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import get_site
from veupathdb_mcp.catalog import get_search_parameters, search_for_searches

from strategist.ai.agents._model_resolution import resolve_orchestrator_model_entry
from strategist.devtools.benchmark_golds import (
    ReadingTarget,
    materialize_reading,
    optional_wdk_token,
)
from strategist.devtools.chat import EnvToken
from strategist.evals.case import EvalCase
from strategist.evals.geneset import GoldReading, GoldStepSpec
from strategist.evals.scoring import ObservedOutcome
from strategist.jobs.auth_context import attach_application, attach_wdk_auth
from strategist.platform.model_keys import keyed_model
from strategist.services.wdk_build import site_build

logger = structlog.get_logger(__name__)
BaselineKind = Literal["do-nothing", "single-search", "no-tools"]
_SINGLE_SEARCH_LIMIT = 5
_NO_TOOLS_INSTRUCTIONS = (
    "You generate VEuPathDB WDK strategy trees as structured JSON. "
    "Return a valid GoldReading with search names and parameters from your "
    "knowledge of VEuPathDB; use __combine__ with operator INTERSECT, UNION, "
    "MINUS, RMINUS, LONLY, RONLY, or COLOCATE for combine nodes."
)


def _signature(spec: GoldStepSpec) -> str:
    if spec.operator is not None and spec.primary_input and spec.secondary_input:
        return (
            f"({_signature(spec.primary_input)} {spec.operator.value} "
            f"{_signature(spec.secondary_input)})"
        )
    if spec.primary_input is not None:
        return f"{spec.search_name}({_signature(spec.primary_input)})"
    return spec.search_name


def _step_count(spec: GoldStepSpec) -> int:
    count = 1
    if spec.primary_input is not None:
        count += _step_count(spec.primary_input)
    if spec.secondary_input is not None:
        count += _step_count(spec.secondary_input)
    return count


async def _predict_reading(case: EvalCase, model_id: str | None) -> GoldReading:
    entry = resolve_orchestrator_model_entry(model_id, None)
    model = infer_model(keyed_model(entry.id))
    agent: Agent[None, GoldReading] = Agent(
        model,
        output_type=GoldReading,
        instructions=_NO_TOOLS_INSTRUCTIONS,
    )
    prompt = f"Site: {case.site_id}\nTurns:\n" + "\n".join(
        f"- {turn}" for turn in case.turns
    )
    result = await agent.run(prompt)
    return result.output


async def _materialize_outcome(
    case: EvalCase,
    reading: GoldReading,
) -> ObservedOutcome:
    build = await site_build(case.site_id)
    host = urlparse(get_site(case.site_id).base_url).hostname or case.site_id
    target = ReadingTarget(
        case_name=f"baseline-{case.name}",
        reading_index=0,
        build=build,
        host=host,
    )
    gene_set = await materialize_reading(case.site_id, reading, target)
    structure = _signature(reading.tree)
    return ObservedOutcome(
        built_strategy=True,
        structure=structure,
        record_type=reading.record_type,
        step_count=_step_count(reading.tree),
        root_operator=reading.tree.operator.value if reading.tree.operator else None,
        root_count=len(gene_set.gene_ids),
        gene_ids=gene_set.gene_ids,
        reply_text=f"Built {structure} returning {len(gene_set.gene_ids)} genes.",
    )


async def _single_search(case: EvalCase) -> ObservedOutcome:
    matches = await search_for_searches(
        case.site_id,
        None,
        case.turns[0],
        about=None,
        limit=_SINGLE_SEARCH_LIMIT,
    )
    if not matches:
        return ObservedOutcome(built_strategy=False, reply_text="")
    hit = matches[0]
    param_result = await get_search_parameters(
        SearchContext(
            site_id=case.site_id,
            search_name=hit.name,
            record_type=hit.record_type,
        )
    )
    defaults = {
        param.name: param.default_value
        for param in param_result.parameters
        if param.default_value is not None
    }
    reading = GoldReading(
        record_type=hit.record_type,
        tree=GoldStepSpec(search_name=hit.name, parameters=defaults),
    )
    try:
        return await _materialize_outcome(case, reading)
    except VEuPathDBError as exc:
        logger.warning(
            "Single-search baseline failed to build on WDK",
            case=case.name,
            search=hit.name,
            error=str(exc),
        )
        return ObservedOutcome(built_strategy=False, reply_text="")


async def _no_tools(case: EvalCase, model_id: str | None) -> ObservedOutcome:
    reading = await _predict_reading(case, model_id)
    try:
        return await _materialize_outcome(case, reading)
    except VEuPathDBError as exc:
        logger.warning(
            "No-tools baseline failed to build on WDK",
            case=case.name,
            error=str(exc),
        )
        return ObservedOutcome(built_strategy=False, reply_text="")


async def run_baseline_case(
    case: EvalCase,
    baseline: BaselineKind,
    *,
    wdk_token: EnvToken | None = None,
    model_id: str | None = None,
) -> ObservedOutcome:
    """Evaluate one case under a benchmark baseline policy."""
    if baseline == "do-nothing":
        return ObservedOutcome(built_strategy=False, reply_text="")
    token = await optional_wdk_token(case.site_id, wdk_token)
    async with attach_application(), attach_wdk_auth(token):
        if baseline == "single-search":
            return await _single_search(case)
        return await _no_tools(case, model_id)


__all__ = ["BaselineKind", "run_baseline_case"]
