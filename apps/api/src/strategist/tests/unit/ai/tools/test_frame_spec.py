"""``set_criterion``: the parameter sheet, the search registry, the record.

The scaffolding at the top is shared with the other frame test modules.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import JsonValue
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    VocabOption,
)
from veupathdb.domain.strategy import StepValidation
from veupathdb.errors import ValidationError
from veupathdb.wdk import WDKParameter, WDKSearch, WDKSearchResponse
from veupathdb_mcp.catalog import (
    ParameterInfo,
    ParamFetcher,
    ResolvedParams,
    ValidatedParams,
    searches,
)

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone import (
    _frame_canonical,
    _frame_proposals,
    frame_spec,
)
from strategist.ai.tools.standalone._frame_answers import AnsweredRequirement
from strategist.ai.tools.standalone._frame_rationale import SearchChoice
from strategist.ai.tools.standalone._frame_result import SetCriterionResult
from strategist.ai.tools.standalone.frame_drop import drop_criterion
from strategist.ai.tools.standalone.frame_spec import set_criterion
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OpenSlot,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies import sheet_params
from strategist.tests._support.catalog_builders import ParamsAt
from strategist.tests._support.catalog_reads import listing
from strategist.tests._support.record_classes import list_every_search_under
from strategist.tests._support.recorded_counts import no_measurements
from strategist.tests._support.recorded_searches import no_count
from strategist.tests._support.sheets import declarations
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools.conftest import agent_run_context

Proposals = dict[str, JsonValue]


def _transcript_session() -> StrategySession:
    """A session holding one transcript graph, which every criterion binds on."""
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
    graph.record_type = "transcript"
    session.add_graph(graph)
    return session


def frame_ctx(state: AgentToolState) -> RunContext[AgentDeps]:
    return agent_run_context(agent_state=state, strategy_session=_transcript_session())


def param_info(
    name: str, param_type: str = "string", **fields: object
) -> ParameterInfo:
    defaults: dict[str, object] = {
        "name": name,
        "display_name": name,
        "type": param_type,
        "required": True,
        "is_visible": True,
        "site_set": False,
        "help": "",
    }
    return ParameterInfo.model_validate(defaults | fields)


def no_sheet(_context: dict[str, str]) -> list[ParameterInfo]:
    return []


def serve_params(
    monkeypatch: pytest.MonkeyPatch,
    at: ParamsAt = no_sheet,
    declared: Sequence[WDKParameter] = (),
) -> None:
    """Each read answers ``declared`` when given, else the declarations of the
    sheet ``at`` gives."""
    list_every_search_under(monkeypatch, "transcript")

    def _fetch_at(*_args: object) -> ParamFetcher:
        async def fetch_at(context: dict[str, str]) -> list[WDKParameter]:
            return list(declared) or declarations(at(context))

        return fetch_at

    monkeypatch.setattr(frame_spec, "wdk_fetch_at", _fetch_at)


def serve_definition(
    monkeypatch: pytest.MonkeyPatch,
    parameters: list[WDKParameter] | None = None,
    **fields: object,
) -> list[str]:
    list_every_search_under(monkeypatch, "transcript")
    reads: list[str] = []

    async def _details(
        record_type: str, name: str, *, expand_params: bool = True
    ) -> WDKSearchResponse:
        del record_type, expand_params
        reads.append(name)
        return WDKSearchResponse(
            search_data=WDKSearch.model_validate(
                {"url_segment": name, "parameters": parameters or [], **fields}
            ),
            validation=StepValidation(level="NONE", is_valid=False),
        )

    client = MagicMock()
    client.get_search_details = _details
    client.get_search_details_with_params = _details
    monkeypatch.setattr(searches, "get_wdk_client", lambda _site: client)
    return reads


def serve_catalog(
    monkeypatch: pytest.MonkeyPatch,
    parameters: list[WDKParameter],
    properties: dict[str, list[str]] | None = None,
    **fields: str,
) -> list[SearchContext]:
    list_every_search_under(monkeypatch, "transcript")
    seen: list[SearchContext] = []

    async def _details(
        ctx: SearchContext, **_kw: object
    ) -> tuple[WDKSearchResponse, str]:
        seen.append(ctx)
        return (
            WDKSearchResponse(
                search_data=WDKSearch.model_validate(
                    {
                        "url_segment": ctx.search_name,
                        "parameters": parameters,
                        "properties": properties or {},
                        **fields,
                    }
                ),
                validation=StepValidation(level="NONE", is_valid=False),
            ),
            ctx.record_type,
        )

    monkeypatch.setattr(sheet_params, "fetch_search_details", _details)
    return seen


def no_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """WDK accepts every value and canonicalizes none of them."""

    async def _validate(
        _search: object,
        *,
        stated: Mapping[str, ParamValue],
        callbacks: object,
        **_held: object,
    ) -> ValidatedParams:
        del callbacks
        return ValidatedParams(params=dict(stated))

    monkeypatch.setattr(_frame_canonical, "validate_parameters", _validate)


def serve_search(
    monkeypatch: pytest.MonkeyPatch,
    at: ParamsAt = no_sheet,
    *,
    catalog: list[WDKParameter] | None = None,
    properties: dict[str, list[str]] | None = None,
    declared: Sequence[WDKParameter] = (),
    **fields: str,
) -> list[SearchContext]:
    serve_params(monkeypatch, at, declared)
    serve_definition(monkeypatch)
    no_validation(monkeypatch)
    no_count(monkeypatch)
    no_measurements(monkeypatch)
    serve_site_listing(monkeypatch, [])
    return serve_catalog(monkeypatch, catalog or [], properties, **fields)


def serve_site_listing(
    monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, str]]
) -> None:
    """The site's searches of the record type, as ``list_searches`` answers."""
    monkeypatch.setattr(searches, "list_searches", AsyncMock(return_value=rows))


def default_why(search_name: str, params: Proposals) -> SearchChoice:
    """A choice every seeded listing backs: the first value the call sets."""
    stated = next((name for name, value in params.items() if value is not None), None)
    if stated is None:
        return SearchChoice(
            basis="only_match", term=search_name, reason=f"only {search_name} fits"
        )
    return SearchChoice(basis="parameter", term=stated, reason=f"sets {stated}")


async def set_criterion_as_read(
    ctx: RunContext[AgentDeps],
    *,
    criterion_id: str,
    text: str,
    search_name: str,
    params: Proposals,
) -> ToolReturn[SetCriterionResult]:
    """``set_criterion`` after a listing that names the search, with a reason it backs.

    The researcher's message is the criterion text unless the state holds one.
    """
    state = ctx.deps.agent_state
    state.record_catalog_read(listing([search_name]))
    state.request_messages = state.request_messages or [text]
    return await set_criterion(
        ctx,
        criterion_id=criterion_id,
        text=text,
        search_name=search_name,
        params=params,
        why=default_why(search_name, params),
    )


async def bind(
    state: AgentToolState,
    search_name: str,
    params: Proposals | None = None,
    *,
    criterion_id: str = "c1",
    text: str = "kinases",
    answers: list[AnsweredRequirement] | None = None,
) -> SetCriterionResult:
    """Bind after a listing that names the search, with a reason it backs.

    The researcher's message is the criterion text unless the state holds one.
    """
    state.record_catalog_read(listing([search_name]))
    state.request_messages = state.request_messages or [text]
    return returned(
        await set_criterion(
            frame_ctx(state),
            criterion_id=criterion_id,
            text=text,
            search_name=search_name,
            params=params,
            why=None if params is None else default_why(search_name, params),
            answers=answers,
        ),
        SetCriterionResult,
    )


_ORGANISMS = [
    VocabOption(value="Plasmodium", display="Plasmodium"),
    VocabOption(value="Plasmodium falciparum 3D7", display="P. falciparum 3D7"),
]
_TEXT_FIELDS = [
    VocabOption(value="product", display="product"),
    VocabOption(value="Notes", display="Notes"),
]

KINASE_PARAMS: Proposals = {
    "text_expression": "kinase",
    "text_search_organism": ["Plasmodium"],
    "document_type": None,
    "text_fields": None,
}


def genes_by_text(_context: dict[str, str]) -> list[ParameterInfo]:
    return [
        param_info("text_expression"),
        param_info(
            "text_search_organism", "multi-pick-vocabulary", vocab_leaves=_ORGANISMS
        ),
        param_info("document_type", required=False, default_value="gene"),
        param_info(
            "text_fields",
            "multi-pick-vocabulary",
            required=False,
            vocab_leaves=_TEXT_FIELDS,
            default_value='["product", "Notes"]',
        ),
    ]


def test_drop_criterion_removes_from_criteria_and_records() -> None:
    st = AgentToolState()
    st.frame_set_criterion(
        Criterion(id="c_x", text="disorder fraction", search_name="S1")
    )
    st.frame_set_criterion(Criterion(id="c_keep", text="keep me", search_name="S2"))

    drop_criterion(frame_ctx(st), criterion_id="c_x", reason="search down")

    assert [c.id for c in st.operational_spec_draft.criteria] == ["c_keep"]
    dropped = st.operational_spec_draft.dropped[0]
    assert dropped.text == "disorder fraction"
    assert dropped.reason == "search down"


def test_drop_criterion_unblocks_ready_to_build() -> None:
    # A dropped-but-not-removed criterion with an open param keeps
    # ready_to_build False forever, so nothing recovers from a down search.
    st = AgentToolState()
    st.frame_set_criterion(Criterion(id="ok", text="bound", search_name="S1"))
    st.frame_set_criterion(
        Criterion(
            id="broken",
            text="broken",
            search_name="GenesByOrthologPattern",
            open_params=[OpenSlot(param_name="organism", question="pick")],
        )
    )
    st.operational_spec_draft.structure = SpecStructure(
        root=StructureNode(kind="leaf", criterion_id="ok")
    )
    assert st.operational_spec_draft.ready_to_build is False

    drop_criterion(frame_ctx(st), criterion_id="broken", reason="search down")

    assert st.operational_spec_draft.ready_to_build is True


def test_drop_criterion_unknown_id_raises_model_retry() -> None:
    st = AgentToolState()
    st.frame_set_criterion(Criterion(id="c1", text="a", search_name="S1"))
    with pytest.raises(ModelRetry):
        drop_criterion(frame_ctx(st), criterion_id="nope", reason="x")


def serve_resolution(
    monkeypatch: pytest.MonkeyPatch,
    params: Mapping[str, ParamValue],
    *,
    open_slots: Sequence[OpenSlot] = (),
    unresolved: Sequence[str] = (),
) -> None:
    async def _resolve(**_kw: object) -> ResolvedParams:
        return ResolvedParams(
            params=dict(params),
            open_slots=list(open_slots),
            unresolved_required=list(unresolved),
        )

    monkeypatch.setattr(_frame_proposals, "resolve_params_with_intent", _resolve)


@pytest.mark.asyncio
async def test_set_criterion_retries_on_invalid_resolved_param(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A complete binding whose resolved values WDK rejects must surface a
    # did-you-mean retry at FRAME, not slip through to fail the build.
    st = AgentToolState()
    serve_search(
        monkeypatch,
        lambda _context: [param_info("text_fields", "multi-pick-vocabulary")],
    )
    serve_resolution(
        monkeypatch, {"text_fields": MultiPickValue(values=["product,Notes"])}
    )

    async def _validate(_ctx: object, **_kw: object) -> ValidatedParams:
        raise ValidationError(
            title="Invalid parameter value: Parameter 'text_fields' does not "
            "accept 'product,Notes'."
        )

    monkeypatch.setattr(_frame_canonical, "validate_parameters", _validate)

    with pytest.raises(ModelRetry) as exc:
        await bind(
            st,
            "GenesByText",
            {"text_fields": ["product,Notes"]},
            text="annotated male gametocyte",
        )

    assert "does not accept" in str(exc.value), "the WDK rejection, not a name check"
    assert "text_fields" in str(exc.value)
    assert st.operational_spec_draft.criteria == []


@pytest.mark.asyncio
async def test_set_criterion_skips_validation_when_open_slots(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Open slots mean a required param is unresolved; validating now would
    # falsely trip "missing required".
    st = AgentToolState()
    validated = False
    serve_search(monkeypatch, lambda _context: [])
    serve_resolution(
        monkeypatch,
        {"organism": MultiPickValue(values=["Pf3D7"])},
        open_slots=[OpenSlot(param_name="samples", question="pick")],
        unresolved=["samples"],
    )

    async def _validate(_ctx: object, **_kw: object) -> ValidatedParams:
        nonlocal validated
        validated = True
        return ValidatedParams()

    monkeypatch.setattr(_frame_canonical, "validate_parameters", _validate)

    result = await bind(st, "GenesByRNASeq", {}, text="x")

    assert validated is False
    assert any(s.param_name == "samples" for s in result.open_slots)
    assert st.operational_spec_draft.criteria[0].id == "c1"


@pytest.mark.asyncio
async def test_set_criterion_binds_when_resolved_params_valid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    st = AgentToolState()
    bound = {"organism": MultiPickValue(values=["Pf3D7"])}
    serve_search(monkeypatch, lambda _context: [])
    serve_resolution(monkeypatch, bound)

    async def _validate(_ctx: object, **_kw: object) -> ValidatedParams:
        return ValidatedParams(params=dict(bound))

    monkeypatch.setattr(_frame_canonical, "validate_parameters", _validate)

    result = await bind(st, "GenesWithSignalPeptide", {}, text="x")

    assert isinstance(result, SetCriterionResult)
    assert result.criterion_id == "c1"
    assert result.search_name == "GenesWithSignalPeptide"
    # Report the bound VALUE, not just the name: a silently wrong binding is
    # invisible when only names come back.
    assert result.resolved_params == {"organism": ["Pf3D7"]}
    assert result.open_slots == []
    # A proposal already carries the names, so the template would only repeat them.
    assert result.params_template == {}
    assert st.operational_spec_draft.criteria[0].id == "c1"
