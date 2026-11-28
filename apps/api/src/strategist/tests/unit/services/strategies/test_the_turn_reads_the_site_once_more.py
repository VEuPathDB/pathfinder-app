from __future__ import annotations

from typing import Any

import pytest
from assistant_core.capabilities.stable_instructions import StableInstructions
from pydantic_ai import ModelRetry
from pydantic_ai.capabilities.abstract import AbstractCapability
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition
from veupathdb.domain.parameters import HeldValue, StringValue
from veupathdb.wdk import turn_reads

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead import sites_fold
from strategist.ai.lead.answered_strategy import (
    take_the_sites_fold,
    the_strategy_now_answers_to,
)
from strategist.ai.lead.lead_agent import build_lead_agent
from strategist.ai.lead.lead_pins import pinned_operational_spec
from strategist.ai.lead.pre_turn import stated_spec_of
from strategist.ai.lead.sites_fold import TakeTheSitesFold
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.operations import (
    UpdateStepParamsOp,
    UpdateStrategyMetaOp,
)
from strategist.platform.errors import SiteUnavailableError
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.spec_build import build_strategy_from_spec
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.holding_wdk import HoldingWDK
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state
from strategist.tests.unit.services.strategies.test_a_build_turn_reads_once import (
    _SITE,
    _leaf,
)
from strategist.tests.unit.services.strategies.test_a_turns_stale_copy_is_not_a_move import (
    _built,
    _held,
    _puts,
    wdk,
)

__all__ = ["wdk"]

_REFUSED = "refused after the commit"


async def _framed(
    deps: StrategyMutationContext,
) -> tuple[PipelineState, OperationalSpec]:
    graph = deps.strategy_session.graph
    assert graph is not None
    ast = graph.to_strategy_ast()
    assert ast is not None
    spec = await stated_spec_of(ast, site_id=_SITE, goal="kinases")
    state = pipeline_state(user_prompt="kinases")
    state.domain.operational_spec = spec
    the_strategy_now_answers_to(state, spec, graph)
    return state, spec


def _stated(state: PipelineState) -> object:
    spec = state.domain.operational_spec
    assert spec is not None
    return spec.criteria[0].resolved_params["text_expression"].value


async def _folded(
    wdk: HoldingWDK,
) -> tuple[StrategyMutationContext, int, PipelineState]:
    deps, step = await _built(wdk)
    state, _ = await _framed(deps)
    wdk.steps[step]["searchConfig"]["parameters"]["text_expression"] = "rhoptry"
    await apply_operations_and_commit(
        deps=deps, ops=[UpdateStrategyMetaOp(name="Kinases")]
    )
    return deps, step, state


async def test_a_value_the_turn_set_after_the_fold_is_not_an_outside_change(
    wdk: HoldingWDK,
) -> None:
    with turn_reads():
        deps, _step, state = await _folded(wdk)
        before = _stated(state)
        await apply_operations_and_commit(
            deps=deps,
            ops=[
                UpdateStepParamsOp(
                    step_id="step_a",
                    parameters={"text_expression": StringValue(value="protease")},
                )
            ],
        )
        changes = await take_the_sites_fold(state, deps.strategy_session, site_id=_SITE)

    assert changes.moved is False
    assert _stated(state) == before


async def test_a_stored_default_the_site_holds_otherwise_is_not_written(
    wdk: HoldingWDK,
) -> None:
    with turn_reads():
        deps, step = await _built(wdk)
        graph = deps.strategy_session.graph
        assert graph is not None
        graph.steps["step_a"].parameters["document_type"] = StringValue(value="gene")
        wdk.steps[step]["searchConfig"]["parameters"]["document_type"] = "pseudogene"
        since = len(wdk.writes)
        await build_strategy_from_spec(deps=deps, root=_leaf())

    assert _puts(wdk, step, since) == []
    assert _held(wdk, step, "document_type") == "pseudogene"


async def test_a_step_whose_write_was_refused_keeps_the_sites_values(
    wdk: HoldingWDK,
) -> None:
    protease = UpdateStepParamsOp(
        step_id="step_a",
        parameters={"text_expression": StringValue(value="protease")},
    )
    with turn_reads():
        deps, step = await _built(wdk)
        wdk.refuses_once.add("search-config put")
        await apply_operations_and_commit(deps=deps, ops=[protease])
        assert "step_a" in ensure_sync_state(deps.strategy_session).wdk_push_errors
        wdk.steps[step]["searchConfig"]["parameters"]["document_type"] = "pseudogene"
        since = len(wdk.writes)
        await apply_operations_and_commit(
            deps=deps, ops=[UpdateStrategyMetaOp(name="Kinases")]
        )

    assert [
        (p["text_expression"], p["document_type"]) for p in _puts(wdk, step, since)
    ] == [("protease", "pseudogene")]


async def test_rendering_the_leads_spec_writes_nothing(wdk: HoldingWDK) -> None:
    with turn_reads():
        deps, _step, state = await _folded(wdk)
        ctx = run_context_for(lead_deps(state, strategy_session=deps.strategy_session))
        before = state.domain.model_copy(deep=True)
        pinned_operational_spec(ctx)

    assert state.domain == before


async def test_the_call_that_committed_lands_the_sites_fold(wdk: HoldingWDK) -> None:
    with turn_reads():
        deps, _step, state = await _folded(wdk)
        ctx = run_context_for(lead_deps(state, strategy_session=deps.strategy_session))
        stale = _stated(state)
        landed = await TakeTheSitesFold().wrap_tool_execute(
            ctx,
            call=ToolCallPart(tool_name="edit_strategy", args={}),
            tool_def=ToolDefinition(name="edit_strategy"),
            args={},
            handler=_returns_done,
        )

    assert (stale != HeldValue(wire="rhoptry"), landed) == (True, "done")
    assert _stated(state) == HeldValue(wire="rhoptry")


async def test_a_call_that_raises_after_its_commit_lands_the_sites_fold(
    wdk: HoldingWDK,
) -> None:
    with turn_reads():
        deps, _step, state = await _folded(wdk)
        ctx = run_context_for(lead_deps(state, strategy_session=deps.strategy_session))
        with pytest.raises(ModelRetry, match=_REFUSED):
            await TakeTheSitesFold().wrap_tool_execute(
                ctx,
                call=ToolCallPart(tool_name="edit_strategy", args={}),
                tool_def=ToolDefinition(name="edit_strategy"),
                args={},
                handler=_raises_after_the_commit,
            )

    assert _stated(state) == HeldValue(wire="rhoptry")


async def test_a_tool_failure_stands_when_the_fold_beside_it_cannot_read_the_site(
    wdk: HoldingWDK, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _unread(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise SiteUnavailableError(_SITE, "ConnectError")

    monkeypatch.setattr(sites_fold, "take_the_sites_fold", _unread)
    with turn_reads():
        deps, _step, state = await _folded(wdk)
        ctx = run_context_for(lead_deps(state, strategy_session=deps.strategy_session))
        with pytest.raises(ModelRetry, match=_REFUSED):
            await TakeTheSitesFold().wrap_tool_execute(
                ctx,
                call=ToolCallPart(tool_name="edit_strategy", args={}),
                tool_def=ToolDefinition(name="edit_strategy"),
                args={},
                handler=_raises_after_the_commit,
            )


async def _returns_done(args: dict[str, Any]) -> str:
    del args
    return "done"


async def _raises_after_the_commit(args: dict[str, Any]) -> str:
    del args
    raise ModelRetry(_REFUSED)


def test_the_fold_lands_before_the_pinned_sections_are_read_again() -> None:
    leaves: list[AbstractCapability[Any]] = []
    build_lead_agent()._root_capability.apply(leaves.append)

    kinds = [type(leaf) for leaf in leaves]

    assert kinds.index(StableInstructions) < kinds.index(TakeTheSitesFold)
