from __future__ import annotations

import pytest
from assistant_core.conversation.serde import build_checkpoint_serde
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    PHYLETIC_EXPRESSION_SEARCH,
    PhyleticTree,
    StringValue,
)
from veupathdb_mcp.catalog import PhyleticExpressionResult, PhyleticPattern
from veupathdb_mcp.wdk import ComputedComparisonResult

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import tools
from strategist.ai.tools.standalone import orthomcl_expressions
from strategist.ai.tools.standalone.orthomcl_expressions import (
    ComputedComparison,
    WrittenExpression,
)
from strategist.ai.tools.standalone.stated_typing import StatedStepNode
from strategist.assistants.strategist_spec import STRATEGIST_CHECKPOINT_TYPES
from strategist.domain.strategy.expression_handles import expression_handle
from strategist.domain.strategy.session import StrategySession
from strategist.tests._support.computed_comparison import COMPARISON
from strategist.tests._support.phyletic_search import PHYLETIC_SEARCH
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_stated_reads
from strategist.tests._support.synthetic_taxonomy import pattern, synthetic_tree
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai._single_turns import (
    empty_strategy,
    single_context,
    stub_api,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    leaf,
    session_with,
)

pytestmark = pytest.mark.unrecorded_searches(PHYLETIC_EXPRESSION_SEARCH)

__all__ = ["stub_api"]

_MORE_IN_ME49 = " OR ".join(f"pfal={n} AND tgon>={n + 1}" for n in range(112))
_COUNTED = {
    "kind": "compare",
    "left": {"kind": "codes", "codes": ["FERN"]},
    "right": {"kind": "codes", "codes": ["MOSS"]},
    "reading": "per_genome",
    "condition": "more_than",
}


async def _tree(site_id: str) -> PhyleticTree | None:
    del site_id
    return synthetic_tree()


def _answered(
    monkeypatch: pytest.MonkeyPatch,
    answer: PhyleticExpressionResult | ComputedComparisonResult,
) -> None:
    async def _write(
        site_id: str, written: PhyleticPattern
    ) -> PhyleticExpressionResult | ComputedComparisonResult:
        del site_id, written
        return answer

    monkeypatch.setattr(orthomcl_expressions, "ortho_taxonomy", _tree)
    monkeypatch.setattr(orthomcl_expressions, "answer_phyletic_pattern", _write)
    serve_stated_reads(monkeypatch, [*recorded_searches().values(), PHYLETIC_SEARCH])


def _the_expression_more_in_me49(monkeypatch: pytest.MonkeyPatch) -> None:
    _answered(
        monkeypatch,
        PhyleticExpressionResult(
            site_id="orthomcl",
            expression=_MORE_IN_ME49,
            reading="more proteins in tgon than in pfal",
            groups=479,
            codes=("pfal", "tgon"),
            maximum_reads=0,
        ),
    )


async def _written(ctx: RunContext[LeadDeps]) -> WrittenExpression:
    result = await tools.write_phyletic_expression(ctx, pattern(_COUNTED))
    return returned(result, WrittenExpression)


def _phyletic_step(value: str) -> StatedStepNode:
    return StatedStepNode(
        id="n",
        search_name=PHYLETIC_EXPRESSION_SEARCH,
        parameters={PHYLETIC_EXPRESSION_PARAM: value},
    )


def _sent_expressions(stub_api: StubAPI) -> list[str]:
    return [
        call.kwargs["parameters"][PHYLETIC_EXPRESSION_PARAM]
        for call in stub_api.named("create_step")
    ]


async def test_a_written_expression_comes_back_as_its_handle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _the_expression_more_in_me49(monkeypatch)

    written = await _written(single_context(empty_strategy()))

    assert len(_MORE_IN_ME49) == 2690
    assert (written.handle, written.groups) == (expression_handle(_MORE_IN_ME49), 479)
    assert "pfal=111" not in written.model_dump_json()


async def test_a_build_sends_the_expression_its_handle_names(
    monkeypatch: pytest.MonkeyPatch, stub_api: StubAPI
) -> None:
    _the_expression_more_in_me49(monkeypatch)
    session = empty_strategy()
    ctx = single_context(session)
    written = await _written(ctx)

    await tools.build_strategy(ctx, _phyletic_step(written.handle))

    assert _sent_expressions(stub_api) == [_MORE_IN_ME49]


async def test_a_resumed_turn_reads_the_handle_from_the_checkpoint(
    monkeypatch: pytest.MonkeyPatch, stub_api: StubAPI
) -> None:
    _the_expression_more_in_me49(monkeypatch)
    session = empty_strategy()
    parked = single_context(session)
    written = await _written(parked)
    serde = build_checkpoint_serde(STRATEGIST_CHECKPOINT_TYPES)
    restored = serde.loads_typed(serde.dumps_typed(parked.deps.state.domain))
    assert isinstance(restored, StrategyDomainState)
    resumed = single_context(session)
    resumed.deps.state.domain = restored

    await tools.build_strategy(resumed, _phyletic_step(written.handle))

    assert _sent_expressions(stub_api) == [_MORE_IN_ME49]


def test_a_handle_the_strategy_shows_reads_as_the_expression_it_holds() -> None:
    held = leaf(
        "p",
        {PHYLETIC_EXPRESSION_PARAM: StringValue(value=_MORE_IN_ME49)},
        search_name=PHYLETIC_EXPRESSION_SEARCH,
    )
    session: StrategySession = session_with(held, {"p": 7})
    handle = expression_handle(_MORE_IN_ME49)

    stated = (
        single_context(session)
        .deps.resolving()
        .stated({PHYLETIC_EXPRESSION_PARAM: handle})
    )

    assert stated == {PHYLETIC_EXPRESSION_PARAM: _MORE_IN_ME49}


async def test_a_handle_no_expression_was_written_under_is_refused(
    monkeypatch: pytest.MonkeyPatch, stub_api: StubAPI
) -> None:
    _the_expression_more_in_me49(monkeypatch)
    unwritten = expression_handle("pfal=0 AND tgon>=1")

    with pytest.raises(ModelRetry, match=unwritten):
        await tools.build_strategy(
            single_context(empty_strategy()), _phyletic_step(unwritten)
        )

    assert stub_api.named("create_step") == []


async def test_a_computed_comparison_is_kept_in_the_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _answered(monkeypatch, COMPARISON)
    ctx = single_context(empty_strategy())

    shown = returned(
        await tools.write_phyletic_expression(ctx, pattern(_COUNTED)),
        ComputedComparison,
    )

    assert list(ctx.deps.state.domain.computed_comparisons) == [shown.handle]
