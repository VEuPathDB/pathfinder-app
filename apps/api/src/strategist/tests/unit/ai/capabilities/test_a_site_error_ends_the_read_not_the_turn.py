"""A read the site does not answer fails as one tool call; the turn goes on."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from pydantic_ai.capabilities.abstract import AbstractCapability
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition
from veupathdb.errors import WDKError
from veupathdb.wdk import WDKSearch, WDKStepTree

from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.capabilities.site_reads import (
    SiteReadFailures,
    site_failure,
)
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.single.agent import build_single_agent
from strategist.ai.tools.standalone import step_ids
from strategist.ai.tools.standalone._sample_page import SampledRecords
from strategist.domain.strategy.session import StrategySession
from strategist.services.eda import analysis_kinds
from strategist.services.experiment import variant_comparison
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.classed_strategy import classed_strategy
from strategist.tests._support.qa_recording import needs_suite_recordings
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests._support.streamed_model import streamed
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

# The 5,850-gene union of a trichdb strategy, read five genes at a time.
_UNION_STEP = 441173103
_PROMPT = "Which genes are in the result?"
_ANSWERED = "The site did not answer the listing."


def _calls_once(tool_name: str, args: dict[str, Any]) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        judged = judge_reply(info)
        if judged is not None:
            return judged
        if _returns(messages, tool_name):
            return ModelResponse(parts=[TextPart(content=_ANSWERED)])
        return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=args)])

    return streamed(respond)


_LISTING = _calls_once("read_step_ids", {"limit": 5})


def _session() -> StrategySession:
    session = classed_strategy("trichdb", {"step_union": _UNION_STEP})
    session.sync_state = WDKSyncState(
        wdk_step_ids={"step_union": _UNION_STEP},
        wdk_strategy_id=330600001,
        wdk_step_tree=WDKStepTree(step_id=_UNION_STEP),
    )
    return session


def _rows_offered(deps: LeadDeps) -> LeadDeps:
    deps.state.turn_markers.rows_offered = True
    return deps


def _deps() -> LeadDeps:
    bind_scripted_scope("trichdb", _PROMPT)
    return _rows_offered(
        lead_deps(
            pipeline_state("trichdb", user_prompt=_PROMPT),
            strategy_session=_session(),
        )
    )


def _timed_out() -> WDKError:
    error = WDKError("Request failed after retries: ReadTimeout", status=502)
    error.__cause__ = httpx.ReadTimeout("")
    return error


def _refusing_read(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    async def _refuse(site_id: str, step_id: int, **kwargs: object) -> SampledRecords:
        del site_id, step_id, kwargs
        raise error

    monkeypatch.setattr(step_ids, "sample_page", _refuse)


def _returns(messages: list[ModelMessage], tool: str) -> list[tuple[str, str]]:
    return [
        (part.outcome, str(part.content))
        for message in messages
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_name == tool
    ]


def _id_reads(messages: list[ModelMessage]) -> list[tuple[str, str]]:
    return _returns(messages, "read_step_ids")


async def test_a_read_the_site_breaks_off_leaves_the_turn_on_an_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _refusing_read(monkeypatch, _timed_out())
    deps = _deps()

    result = await build_single_agent().run(_PROMPT, deps=deps, model=_LISTING)

    assert result.output == _ANSWERED
    assert _id_reads(result.all_messages()) == [
        (
            "failed",
            (
                "read_step_ids got no answer from the site (HTTP 502: VEuPathDB "
                "service error: Request failed after retries: ReadTimeout). Nothing "
                "was read and the strategy is unchanged. Say that the site did not "
                "answer this read, and answer from what the turn already holds."
            ),
        )
    ]
    assert deps.state.turn_markers.listings == {}


@pytest.mark.parametrize("status", [401, 403])
async def test_a_sign_in_refusal_is_no_site_failure(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    """An identity refusal reaches the turn's error path, which reports it."""
    _refusing_read(monkeypatch, WDKError("login required", status=status))

    with pytest.raises(WDKError):
        await build_single_agent().run(_PROMPT, deps=_deps(), model=_LISTING)


async def test_a_site_error_in_a_tool_that_writes_is_not_answered() -> None:
    """A write the site broke off is no read; the turn's error path owns it."""
    capability = SiteReadFailures[Any](reads=READ_ONLY_TOOLS)

    with pytest.raises(WDKError):
        await capability.on_tool_execute_error(
            MagicMock(),
            call=ToolCallPart(tool_name="delete_step", args={}, tool_call_id="tc"),
            tool_def=ToolDefinition(name="delete_step", parameters_json_schema={}),
            args={},
            error=_timed_out(),
        )


_COMPARE_PROMPT = "How do the two counts compare?"
_COMPARISON = _calls_once(
    "compare_search_variants",
    {
        "reason": "to compare the fields",
        "variants": [
            {
                "label": "product field",
                "search_name": "GenesByText",
                "parameters": {
                    "text_expression": "kinase",
                    "text_fields": ["product"],
                    "document_type": "gene",
                    "text_search_organism": ["Plasmodium falciparum 3D7"],
                },
            },
            {
                "label": "product and notes",
                "search_name": "GenesByText",
                "parameters": {
                    "text_expression": "kinase",
                    "text_fields": ["product", "Notes"],
                    "document_type": "gene",
                    "text_search_organism": ["Plasmodium falciparum 3D7"],
                },
            },
        ],
    },
)
_NOT_ON_RECORD_TYPE = (
    'There is no search "GenesByText" associated with record type "GeneRecordClass"'
)


@needs_suite_recordings
async def test_a_site_refusal_in_a_comparison_is_one_failed_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _refuse(
        site_id: str, record_type: str, search_name: str, context: dict[str, str]
    ) -> list[object]:
        del site_id, record_type, search_name, context
        raise WDKError(_NOT_ON_RECORD_TYPE, status=404)

    async def _refuse_the_definition(
        site_id: str, record_type: str, search_name: str
    ) -> WDKSearch:
        del site_id, record_type, search_name
        raise WDKError(_NOT_ON_RECORD_TYPE, status=404)

    monkeypatch.setattr(variant_comparison, "search_parameters", _refuse)
    monkeypatch.setattr(
        analysis_kinds, "read_search_definition", _refuse_the_definition
    )
    bind_scripted_scope("plasmodb", _COMPARE_PROMPT)
    state = pipeline_state("plasmodb", user_prompt=_COMPARE_PROMPT)
    deps = _rows_offered(
        lead_deps(state, strategy_session=StrategySession(site_id="plasmodb"))
    )

    result = await build_single_agent().run(
        _COMPARE_PROMPT, deps=deps, model=_COMPARISON
    )

    assert result.output == _ANSWERED
    assert _returns(result.all_messages(), "compare_search_variants") == [
        (
            "failed",
            (
                "The site refused compare_search_variants (HTTP 404: VEuPathDB "
                f"service error: {_NOT_ON_RECORD_TYPE}). Nothing was read and the "
                "strategy is unchanged. Correct the arguments the site names, or "
                "say that the site refused this read."
            ),
        )
    ]


def test_the_single_agent_carries_the_site_read_seam_over_its_reads() -> None:
    leaves: list[AbstractCapability[Any]] = []
    build_single_agent()._root_capability.apply(leaves.append)

    seams = [leaf for leaf in leaves if isinstance(leaf, SiteReadFailures)]

    assert len(seams) == 1
    assert {
        "read_step_ids",
        "read_gene_record",
        "get_strategy",
        "inspect_draft",
        "compare_search_variants",
    } <= seams[0].reads


def test_a_connection_the_site_breaks_mid_body_is_a_site_failure() -> None:
    error = httpx.RemoteProtocolError(
        "peer closed connection without sending complete message body "
        "(incomplete chunked read)"
    )

    assert site_failure(error) is True
