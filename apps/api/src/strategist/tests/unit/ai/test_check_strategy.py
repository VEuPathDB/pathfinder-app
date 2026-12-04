from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from pydantic import JsonValue, ValidationError
from pydantic_ai import RunContext
from pydantic_ai.exceptions import (
    ContentFilterError,
    ModelAPIError,
    ModelEmptyResponseError,
)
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
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
)
from veupathdb.wdk import WDKSearch
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import SearchMatch

from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single.check_strategy import (
    JUDGE_INSTRUCTIONS,
    JudgeVerdict,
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
from strategist.services.strategies import organism_params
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
    session.sync_state = WDKSyncState(step_counts={"signal": 288})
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


_PF = "Plasmodium falciparum 3D7"
_PV = "Plasmodium vivax P01"


def _leaf(step_id: str, search: str, organism: str) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name=search,
        parameters={"organism": MultiPickValue(values=[organism])},
    )


def _tree_session(right: StrategyStepNode) -> StrategySession:
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="Both", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="both",
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=_leaf("signal", "GenesWithSignalPeptide", _PF),
            secondary_input=right,
        )
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        step_counts=dict.fromkeys(graph.steps, 40),
    )
    return session


@pytest.fixture
def marked_organisms(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every search lists under transcript and marks `organism`; no tree is read."""

    async def _listed(_site: str, names: Iterable[str]) -> dict[str, str]:
        return dict.fromkeys(names, "transcript")

    async def _marked(_site: str, _record_type: str, _name: str) -> str:
        return "organism"

    async def _definition(_site: str, _record_type: str, name: str) -> WDKSearch:
        return WDKSearch.model_validate({"urlSegment": name, "parameters": []})

    monkeypatch.setattr(organism_params, "search_record_types", _listed)
    monkeypatch.setattr(organism_params, "organism_parameter", _marked)
    monkeypatch.setattr(organism_params, "read_search_definition", _definition)


@pytest.mark.asyncio
@pytest.mark.usefixtures("marked_organisms")
async def test_an_intersect_of_two_organisms_is_flagged_with_no_marks_held() -> None:
    session = _tree_session(_leaf("tm", "GenesByTransmembraneDomains", _PV))
    ctx = _context(_Judge({"matches_the_request": True}), session)

    found = await check_strategy(ctx, [])

    assert session.sync_state is not None
    assert session.sync_state.organism_params == {}
    assert [m.kind for m in found.mismatches] == ["organisms_differ"]
    assert found.mismatches[0].detail.startswith(
        f"Cannot INTERSECT steps with different organism scopes ({_PF} vs {_PV})."
    )


@pytest.mark.asyncio
@pytest.mark.usefixtures("marked_organisms")
async def test_organisms_joined_by_an_ortholog_transform_pass_with_no_marks_held() -> (
    None
):
    carried = StrategyStepNode(
        id="carried",
        search_name="GenesByOrthologs",
        parameters={"organism": MultiPickValue(values=[_PF])},
        primary_input=_leaf("tm", "GenesByTransmembraneDomains", _PV),
    )
    ctx = _context(_Judge({"matches_the_request": True}), _tree_session(carried))

    found = await check_strategy(ctx, [])

    assert found.mismatches == []


@pytest.mark.asyncio
async def test_a_criterion_a_later_lookup_finds_is_not_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    close = SearchMatch(
        name="GenesWithGpiAnchor",
        display_name="GPI anchor",
        description="Find genes by predicted GPI anchor",
        record_type="transcript",
        relevance=1.0,
        semantic_similarity=0.72,
    )
    faint = replace(close, name="GenesByExportPred", semantic_similarity=0.2)
    monkeypatch.setattr(
        catalog, "search_for_searches", AsyncMock(side_effect=[[faint], [close]])
    )
    serve_no_other_sites(monkeypatch)
    judge = _Judge({"matches_the_request": True})
    ctx = _context(judge)

    for query in ("anchor", "predicted GPI anchor"):
        await search_for_searches(
            inner_context(ctx),
            query=query,
            record_type="transcript",
            criterion="GPI anchor",
        )
    found = await check_strategy(ctx, _ASKED)

    assert found.mismatches == []
    assert "no search for" not in judge.prompts[0]


@pytest.mark.asyncio
async def test_a_judge_that_fails_leaves_the_code_checks_and_says_so() -> None:
    def _down(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        model, msg = "function", "the provider did not answer"
        raise ModelAPIError(model, msg)

    ctx = replace(_context(_Judge({})), model=FunctionModel(_down))
    asked = [
        *_ASKED,
        AskedValue(search_name="GenesByText", parameter="text", value="x"),
    ]

    found = await check_strategy(ctx, asked)

    assert found.mismatches == [
        Mismatch(kind="missing_search", detail="No step runs GenesByText."),
        Mismatch(
            kind="not_reviewed",
            detail=(
                "The review of the strategy against the request did not run: "
                "the provider did not answer"
            ),
        ),
    ]


@pytest.mark.parametrize(
    ("kind", "allowed"),
    [
        ("missing_criterion", True),
        ("criterion_not_removed", True),
        ("other_scope", True),
        ("value", True),
        ("operator", True),
        ("no_strategy", False),
        ("unavailable_on_site", False),
        ("not_reviewed", False),
    ],
)
def test_the_judge_may_name_only_a_contradiction(kind: str, allowed: bool) -> None:
    verdict = {
        "matches_the_request": False,
        "mismatches": [{"kind": kind, "detail": "d"}],
    }

    try:
        JudgeVerdict.model_validate(verdict)
    except ValidationError:
        accepted = False
    else:
        accepted = True

    assert accepted is allowed


def test_the_said_messages_are_every_researcher_message_oldest_first() -> None:
    ctx = _context(_Judge({}))

    assert ctx.deps.state.said_messages() == [
        "Genes with a GPI anchor or a signal peptide.",
        "Keep the signal peptide step.",
        "Only the ones in Winnie, please.",
    ]


@pytest.mark.asyncio
async def test_the_judge_runs_on_the_turns_model_settings() -> None:
    seen: list[object] = []
    judge = _Judge({"matches_the_request": True})

    def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append((info.model_settings or {}).get("max_tokens"))
        return judge.answer(messages, info)

    ctx = replace(
        _context(judge), model=FunctionModel(_answer), model_settings={"max_tokens": 77}
    )

    await check_strategy(ctx, _ASKED)

    assert seen == [77]


@pytest.mark.asyncio
async def test_a_judge_request_that_fails_once_is_sent_again() -> None:
    judge = _Judge({"matches_the_request": True})
    calls: list[int] = []

    def _flaky(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls.append(len(calls))
        if len(calls) == 1:
            model, msg = "function", "an empty response"
            raise ModelEmptyResponseError(model, msg)
        return judge.answer(messages, info)

    found = await check_strategy(
        replace(_context(judge), model=FunctionModel(_flaky)), _ASKED
    )

    assert (found.mismatches, len(calls)) == ([], 2)


@pytest.mark.asyncio
async def test_a_judge_the_model_declines_leaves_the_code_checks_and_says_so() -> None:
    def _declines(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        msg = "refused"
        raise ContentFilterError(msg)

    ctx = replace(_context(_Judge({})), model=FunctionModel(_declines))

    found = await check_strategy(
        ctx,
        [*_ASKED, AskedValue(search_name="GenesByText", parameter="text", value="x")],
    )

    assert found.mismatches == [
        Mismatch(kind="missing_search", detail="No step runs GenesByText."),
        Mismatch(
            kind="not_reviewed",
            detail=(
                "The review of the strategy against the request did not run: "
                "the model declined to review it."
            ),
        ),
    ]
