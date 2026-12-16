"""Tests for focused step selection, pinned context, and subtree memory."""

from __future__ import annotations

import dataclasses
from uuid import UUID, uuid4

import pytest
from veupathdb.domain.parameters import SinglePickValue, StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree

from strategist.ai.conversation._turn_helpers import (
    build_turn_start,
    focused_step_input,
)
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.ai.lead import lead_memory_tools
from strategist.ai.lead.lead_memory_tools import remember
from strategist.ai.lead.lead_pins import pinned_focused_step
from strategist.domain.follow_ups import FocusedStep
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.step_subtree import (
    describe_focused_step,
    describe_focused_steps,
    serialize_step_subtree,
)
from strategist.tests._support.recording_memory_store import RecordingMemoryStore
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


def _graph_with_combine() -> StrategyGraph:
    left = StrategyStepNode(
        id="step_1",
        search_name="GenesByTaxon",
        display_name="P. falciparum genes",
        parameters={"organism": SinglePickValue(value="Plasmodium falciparum 3D7")},
    )
    right = StrategyStepNode(
        id="step_2",
        search_name="GenesByEdaSubset_DS_abc",
        display_name="Up in gametocyte",
        parameters={
            "eda_dataset_id": StringValue(value="DS_abc"),
            "eda_analysis_spec": StringValue(value='{"studyId":"DS_abc"}'),
        },
    )
    combine = StrategyStepNode(
        id="step_3",
        search_name="__combine__",
        display_name="Gametocyte P. falciparum genes",
        operator=CombineOp.INTERSECT,
        primary_input=left,
        secondary_input=right,
    )
    graph = StrategyGraph(graph_id="g1", name="Test", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(combine)
    graph.roots = {combine.id}
    return graph


def test_serialize_and_describe_step_subtree() -> None:
    graph = _graph_with_combine()

    subtree = serialize_step_subtree(graph, "step_3")
    assert subtree["id"] == "step_3"
    assert subtree["recordType"] == "transcript"
    assert subtree["operator"] == "INTERSECT"
    assert subtree["primaryInput"] == {
        "id": "step_1",
        "displayName": "P. falciparum genes",
        "searchName": "GenesByTaxon",
        "parameters": {"organism": "Plasmodium falciparum 3D7"},
    }
    assert subtree["secondaryInput"] == {
        "id": "step_2",
        "displayName": "Up in gametocyte",
        "searchName": "GenesByEdaSubset_DS_abc",
        "parameters": {
            "eda_dataset_id": "DS_abc",
            "eda_analysis_spec": '{"studyId":"DS_abc"}',
        },
    }

    summary = describe_focused_step(graph, "step_3")
    assert summary is not None
    assert "step_3" in summary
    assert "step_1" in summary
    assert "eda_dataset_id" not in summary
    assert "eda_analysis_spec" not in summary


def test_focused_step_input_reads_body_field() -> None:
    msg_id = UUID(int=42)
    body = ChatRequestBody.model_validate(
        {
            "conversationId": str(uuid4()),
            "siteId": "plasmodb",
            "focusStepId": "step_3",
            "messages": [
                {
                    "id": str(msg_id),
                    "role": "user",
                    "parts": [{"type": "text", "text": "Save this substrategy"}],
                }
            ],
        }
    )
    start = build_turn_start(
        body, uuid4(), turn_message_id=uuid4(), turn_start_event_id=0
    )

    assert focused_step_input(body, start) == {
        "focused_step": FocusedStep(
            step_id="step_3", step_ids=("step_3",), message_id=msg_id
        )
    }


def test_multi_step_focus_persists_user_badges_and_pins_all_steps() -> None:
    msg_id = UUID(int=43)
    body = ChatRequestBody.model_validate(
        {
            "conversationId": str(uuid4()),
            "siteId": "plasmodb",
            "focusSteps": [
                {"stepId": "step_1", "label": "P. falciparum genes", "subtreeCount": 1},
                {"stepId": "step_2", "label": "Up in gametocyte", "subtreeCount": 1},
            ],
            "messages": [
                {
                    "id": str(msg_id),
                    "role": "user",
                    "parts": [{"type": "text", "text": "Compare these two"}],
                }
            ],
        }
    )
    assert body.last_user_parts[-1] == {
        "type": "data-focused-steps",
        "data": {
            "steps": [
                {"stepId": "step_1", "label": "P. falciparum genes", "subtreeCount": 1},
                {"stepId": "step_2", "label": "Up in gametocyte", "subtreeCount": 1},
            ]
        },
    }

    start = build_turn_start(
        body, uuid4(), turn_message_id=uuid4(), turn_start_event_id=0
    )
    assert focused_step_input(body, start) == {
        "focused_step": FocusedStep(
            step_id="step_1", step_ids=("step_1", "step_2"), message_id=msg_id
        )
    }

    graph = _graph_with_combine()
    multi_summary = describe_focused_steps(graph, ("step_1", "step_2", "step_1"))
    assert multi_summary is not None
    assert "step_1" in multi_summary
    assert "step_2" in multi_summary

    session = StrategySession(site_id="plasmodb")
    session.add_graph(graph)
    ctx = lead_run_context(strategy_session=session)
    ctx.deps.state.user_message_id = msg_id
    ctx.deps.state.focused_step = FocusedStep(
        step_id="step_1", step_ids=("step_1", "step_2"), message_id=msg_id
    )
    pinned = pinned_focused_step(ctx)
    assert pinned is not None
    assert "## Focused steps" in pinned
    assert "P. falciparum genes" in pinned
    assert "Up in gametocyte" in pinned


def test_pinned_focused_step_pins_only_for_matching_message() -> None:
    graph = _graph_with_combine()
    session = StrategySession(site_id="plasmodb")
    session.add_graph(graph)
    msg_id = UUID(int=7)
    ctx = lead_run_context(strategy_session=session)
    ctx.deps.state.user_message_id = msg_id
    ctx.deps.state.focused_step = FocusedStep(step_id="step_3", message_id=msg_id)

    pinned = pinned_focused_step(ctx)
    assert pinned is not None
    assert '"step_id": "step_3"' in pinned
    assert "Gametocyte P. falciparum genes" in pinned

    ctx.deps.state.focused_step = FocusedStep(step_id="step_3", message_id=UUID(int=99))
    assert pinned_focused_step(ctx) is None


async def test_remember_with_step_id_attaches_structured_subtree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graph = _graph_with_combine()
    session = StrategySession(site_id="plasmodb")
    session.add_graph(graph)
    store = RecordingMemoryStore()
    written: list[object] = []
    ctx = lead_run_context(tool_call_id="call_mem", strategy_session=session)
    ctx.deps.runtime = dataclasses.replace(ctx.deps.runtime, memory_store=store)
    monkeypatch.setattr(lead_memory_tools, "get_stream_writer", lambda: written.append)

    out = await remember(
        ctx,
        kind="strategy",
        name="Gametocyte intersection",
        summary="Intersect P. falciparum genes with gametocyte DE subset",
        content={"goal": "Gametocyte candidates", "stepId": "step_3"},
    )

    assert "Gametocyte intersection" in returned(out, str)
    assert len(store.rows) == 1
    saved_value = next(iter(store.rows.values()))
    saved_content = saved_value["content"]
    assert isinstance(saved_content, dict)
    assert saved_content["goal"] == "Gametocyte candidates"
    assert saved_content["subtree"]["id"] == "step_3"
    assert saved_content["subtree"]["operator"] == "INTERSECT"


async def test_remember_with_missing_step_id_warns_without_saving(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = StrategySession(site_id="plasmodb")
    session.add_graph(_graph_with_combine())
    store = RecordingMemoryStore()
    ctx = lead_run_context(tool_call_id="call_mem_missing", strategy_session=session)
    ctx.deps.runtime = dataclasses.replace(ctx.deps.runtime, memory_store=store)
    monkeypatch.setattr(lead_memory_tools, "get_stream_writer", lambda: lambda _: None)

    out = await remember(
        ctx,
        kind="strategy",
        name="Missing",
        summary="Missing step",
        content={"stepId": "no_such_step"},
    )

    assert "not in the current strategy" in returned(out, str)
    assert len(store.rows) == 0
