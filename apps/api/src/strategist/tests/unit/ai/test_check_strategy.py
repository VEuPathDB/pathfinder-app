from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from pydantic import JsonValue
from pydantic_ai import RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import AbstractModel
from pydantic_ai.models.function import AgentInfo, FunctionModel
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree
from veupathdb_mcp import catalog

from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single.check_strategy import (
    JUDGE_INSTRUCTIONS,
    check_strategy,
)
from strategist.ai.tools.standalone.catalog import search_for_searches
from strategist.domain.exchanges import Exchange
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.strategy_check import (
    AskedValue,
    Mismatch,
    StrategyCheck,
)
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools.conftest import serve_no_other_sites

_CF = "Cytauxzoon felis strain Winnie"
_ASKED = [
    AskedValue(search_name="GenesWithSignalPeptide", parameter="organism", value=[_CF])
]
_LINE = (
    "signal: Signal peptide | search=GenesWithSignalPeptide | operator=None "
    f'| inputs=[] | parameters={{"organism": ["{_CF}"]}} | count=288'
)


class _Judge:
    def __init__(self, verdict: dict[str, JsonValue]) -> None:
        self.verdict = verdict
        self.prompts: list[str] = []
        self.instructions: list[str | None] = []

    def answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        match messages:
            case [
                ModelRequest(parts=[UserPromptPart(content=str() as prompt)]) as asked
            ]:
                self.instructions.append(asked.instructions)
                self.prompts.append(prompt)
            case _:
                pytest.fail(f"the judge was asked {messages}")
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, self.verdict)]
        )


def _session() -> StrategySession:
    session = StrategySession(site_id="piroplasmadb")
    graph = StrategyGraph(graph_id="g1", name="Signal", site_id="piroplasmadb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="signal",
            search_name="GenesWithSignalPeptide",
            display_name="Signal peptide",
            parameters={"organism": MultiPickValue(values=[_CF])},
        )
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        step_counts={"signal": 288},
        organism_params={"GenesWithSignalPeptide": "organism"},
    )
    return session


def _context(
    judge: _Judge, session: StrategySession | None = None
) -> RunContext[LeadDeps]:
    ctx = lead_run_context(
        site_id="piroplasmadb",
        user_prompt="Only the ones in Winnie, please.",
        strategy_session=session or _session(),
    )
    ctx.deps.state.domain.exchanges = [
        Exchange(
            said="Genes with a GPI anchor or a signal peptide.", reply="Built it."
        ),
        Exchange(reply="A background task finished.", kind="task_result"),
        Exchange(said="Keep the signal peptide step.", kind="card_answer"),
    ]
    return replace(ctx, model=FunctionModel(judge.answer))


@pytest.mark.asyncio
async def test_a_judge_that_finds_the_request_met_adds_no_mismatch() -> None:
    judge = _Judge(
        {
            "matches_the_request": True,
            "mismatches": [{"kind": "value", "detail": "an invented flag"}],
        }
    )

    found = await check_strategy(_context(judge), _ASKED)

    assert found == StrategyCheck(mismatches=[], strategy=[_LINE])


@pytest.mark.asyncio
async def test_a_judge_that_finds_a_contradiction_adds_it() -> None:
    flagged: dict[str, JsonValue] = {
        "kind": "other_scope",
        "detail": "The step searches another strain.",
    }
    judge = _Judge({"matches_the_request": False, "mismatches": [flagged]})

    found = await check_strategy(_context(judge), _ASKED)

    assert found.mismatches == [Mismatch.model_validate(flagged)]


@pytest.mark.asyncio
async def test_the_judge_reads_every_message_oldest_first_and_one_line_per_step() -> (
    None
):
    judge = _Judge({"matches_the_request": True})

    await check_strategy(_context(judge), _ASKED)

    assert judge.instructions == [JUDGE_INSTRUCTIONS.strip()]
    assert judge.prompts == [
        (
            "Researcher's messages, oldest first:\n"
            "- Genes with a GPI anchor or a signal peptide.\n"
            "- Keep the signal peptide step.\n"
            "- Only the ones in Winnie, please.\n"
            "\n"
            f"Strategy on the site:\n{_LINE}"
        )
    ]


@pytest.mark.asyncio
async def test_the_judges_usage_is_added_to_the_turns_usage() -> None:
    judge = _Judge({"matches_the_request": True})
    ctx = _context(judge)

    await check_strategy(ctx, _ASKED)

    assert (ctx.usage.requests, ctx.usage.total_tokens > 0) == (1, True)


@pytest.mark.asyncio
async def test_no_strategy_asks_no_judge() -> None:
    judge = _Judge({"matches_the_request": True})

    found = await check_strategy(
        _context(judge, StrategySession(site_id="piroplasmadb")), _ASKED
    )

    assert (found.mismatches, judge.prompts) == (
        [Mismatch(kind="no_strategy", detail="The site holds no strategy.")],
        [],
    )


@pytest.mark.asyncio
async def test_a_criterion_a_lookup_found_no_search_for_is_reported_not_judged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(catalog, "search_for_searches", AsyncMock(return_value=[]))
    serve_no_other_sites(monkeypatch)
    judge = _Judge({"matches_the_request": True})
    ctx = _context(judge)

    await search_for_searches(
        inner_context(ctx),
        query="predicted GPI anchor",
        record_type="transcript",
        criterion="GPI anchor",
    )
    found = await check_strategy(ctx, _ASKED)

    assert found.mismatches == [
        Mismatch(
            kind="unavailable_on_site",
            detail=(
                "No search on this site states 'GPI anchor' (looked up as "
                "'predicted GPI anchor'). The reply must say so."
            ),
        )
    ]
    assert judge.prompts[0].split("\n\n")[1] == (
        "Criteria this site has no search for, which the reply reports:\n- GPI anchor"
    )


class _Realtime(AbstractModel):
    @property
    def model_name(self) -> str:
        return "voice"

    @property
    def system(self) -> str:
        return "realtime"


@pytest.mark.asyncio
async def test_a_model_that_answers_no_request_cannot_judge() -> None:
    ctx = replace(_context(_Judge({"matches_the_request": True})), model=_Realtime())

    with pytest.raises(TypeError, match="realtime:voice"):
        await check_strategy(ctx, _ASKED)
