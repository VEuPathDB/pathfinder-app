from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.models.function import FunctionModel
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    PHYLETIC_EXPRESSION_SEARCH,
    StringValue,
)
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.strategy.expression_handles import expression_handle
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.strategy_check import AskedValue, Mismatch
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._strategy_judge import Judge, checked

_HELD = "padl>=1T AND pber>=1T AND pfal+pfag>=1T AND tgon+tgme=0T"
_EVERY_GENOME = "padl>=1T AND pber>=1T AND pfal>=1T AND pfag>=1T AND tgon+tgme=0T"


def _held_pattern() -> StrategySession:
    session = StrategySession(site_id="orthomcl")
    graph = StrategyGraph(graph_id="g1", name="Groups", site_id="orthomcl")
    graph.record_type = "group"
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="pattern",
            search_name=PHYLETIC_EXPRESSION_SEARCH,
            display_name="Phyletic Pattern",
            parameters={PHYLETIC_EXPRESSION_PARAM: StringValue(value=_HELD)},
        )
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(step_counts={"pattern": 832})
    return session


def _context(*written: str) -> RunContext[LeadDeps]:
    ctx = lead_run_context(
        site_id="orthomcl",
        user_prompt=(
            "Ortholog groups present in all Plasmodium species but absent from "
            "Toxoplasma"
        ),
        strategy_session=_held_pattern(),
    )
    ctx.deps.state.domain.written_expressions = {
        expression_handle(text): text for text in written
    }
    return replace(
        ctx, model=FunctionModel(Judge({"matches_the_request": True}).answer)
    )


def _asked(expression: str) -> list[AskedValue]:
    return [
        AskedValue(
            search_name=PHYLETIC_EXPRESSION_SEARCH,
            parameter=PHYLETIC_EXPRESSION_PARAM,
            value=expression_handle(expression),
        )
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("written", [(_HELD,), ()])
async def test_an_asked_handle_is_compared_as_the_expression_it_names(
    written: tuple[str, ...],
) -> None:
    found = await checked(_context(*written), _asked(_HELD))

    assert found.mismatches == []


@pytest.mark.asyncio
async def test_a_handle_of_another_expression_is_a_mismatch_in_full() -> None:
    found = await checked(_context(_EVERY_GENOME), _asked(_EVERY_GENOME))

    assert found.mismatches == [
        Mismatch(
            kind="value",
            detail=(
                f"{PHYLETIC_EXPRESSION_SEARCH}.{PHYLETIC_EXPRESSION_PARAM}: asked "
                f"{_EVERY_GENOME}, site holds ['{_HELD}']"
            ),
        )
    ]


@pytest.mark.asyncio
async def test_a_handle_nothing_holds_is_refused() -> None:
    with pytest.raises(ModelRetry, match="names no phyletic expression"):
        await checked(_context(), _asked(_EVERY_GENOME))
