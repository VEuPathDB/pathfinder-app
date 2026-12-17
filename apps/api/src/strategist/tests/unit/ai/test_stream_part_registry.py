"""Tests for the stream-part registry behind the generated schema index."""

import pytest
from assistant_core.conversation.stream_parts.core_parts import (
    register_core_stream_parts,
)
from assistant_core.conversation.stream_parts.registry import (
    DuplicateStreamPartError,
    InvalidStreamPartNameError,
    StreamPartRegistry,
)
from pydantic import BaseModel
from pydantic.alias_generators import to_camel

from strategist.ai.audit.stream_parts import register_audit_stream_parts
from strategist.ai.strategy_stream_parts import register_strategy_stream_parts
from strategist.assistants.strategist_spec import build_strategist_spec
from strategist.main import create_app

# The set the schema index carried before the registry existed. A registration
# that disappears must fail here, not silently shrink the generated types.
PINNED_SCHEMA_NAMES = frozenset(
    {
        "graph_snapshot",
        "graph_cleared",
        "consult_question",
        "user_question_answer",
        "variant_comparison",
        "column_tally",
        "scored_comparison",
        "gene_set",
        "gene_set_list",
        "turn_usage",
        "background_task_started",
        "task_progress",
        "task_completed",
        "control_test_results",
        "separation_result",
        "turn_stopped",
        "turn_failed",
        "turn_withdrawn",
        "turn_status",
        "conversation_title",
        "lead_usage",
        "strategy_change",
        "tool_summary",
        "facts",
        "memory_retrieved",
        "memory_saved",
        "draft_snapshot",
        "reply_links",
        "focused_steps",
        "follow_ups",
        "work_lines",
        "result_line",
        "scratchpad_updated",
        "tool_approval",
        "code_execution",
        "execution_plan",
    }
)

PINNED_CORE_KINDS = frozenset(
    {
        "data-background-task-started",
        "data-task-progress",
        "data-task-completed",
        "data-turn-usage",
        "data-turn-status",
        "data-turn-stopped",
        "data-turn-failed",
        "data-turn-withdrawn",
        "data-conversation-title",
        "data-tool-summary",
        "data-scratchpad-updated",
        "data-tool-approval",
    }
)

PINNED_STRATEGY_KINDS = frozenset(
    {
        "data-graph-snapshot",
        "data-graph-cleared",
        "data-strategy-change",
        "data-gene-set",
        "data-gene-set-list",
        "data-control-test-results",
        "data-separation-result",
        "data-variant-comparison",
        "data-column-tally",
        "data-scored-comparison",
        "data-facts",
        "data-memory-retrieved",
        "data-memory-saved",
        "data-draft-snapshot",
        "data-reply-links",
        "data-focused-steps",
        "data-follow-ups",
        "data-work-lines",
        "data-result-line",
        "data-lead-usage",
        "data-code-execution",
        "data-execution-plan",
    }
)


PINNED_AUDIT_KINDS = frozenset({"data-audit-start"})


class _Payload(BaseModel):
    value: str = ""


def _full_registry() -> StreamPartRegistry:
    registry = StreamPartRegistry()
    register_core_stream_parts(registry)
    register_strategy_stream_parts(registry)
    return registry


def test_register_rejects_a_duplicate_kind() -> None:
    registry = StreamPartRegistry()
    registry.register("data-thing", _Payload)
    with pytest.raises(DuplicateStreamPartError):
        registry.register("data-thing", _Payload)


def test_register_rejects_a_kind_that_collides_with_a_schema_only_name() -> None:
    registry = StreamPartRegistry()
    registry.register_schema_only("thing", _Payload)
    with pytest.raises(DuplicateStreamPartError):
        registry.register("data-thing", _Payload)


def test_register_rejects_a_kind_without_the_data_prefix() -> None:
    registry = StreamPartRegistry()
    with pytest.raises(InvalidStreamPartNameError):
        registry.register("thing", _Payload)


def test_register_rejects_a_kind_that_is_not_an_identifier() -> None:
    registry = StreamPartRegistry()
    with pytest.raises(InvalidStreamPartNameError):
        registry.register("data-two words", _Payload)


def test_register_accepts_a_namespaced_kind() -> None:
    registry = StreamPartRegistry()
    registry.register("data-other.gene-view", _Payload)
    assert registry.kinds() == frozenset({"data-other.gene-view"})


def test_core_and_strategy_registrations_are_disjoint() -> None:
    core = StreamPartRegistry()
    register_core_stream_parts(core)
    strategy = StreamPartRegistry()
    register_strategy_stream_parts(strategy)
    core_names = {entry.schema_name for entry in core.entries()}
    strategy_names = {entry.schema_name for entry in strategy.entries()}
    assert core_names & strategy_names == set()


def test_registered_set_matches_the_pinned_schema_names() -> None:
    registry = _full_registry()
    assert {entry.schema_name for entry in registry.entries()} == PINNED_SCHEMA_NAMES


def test_registered_kinds_match_the_pinned_kinds() -> None:
    registry = _full_registry()
    assert registry.kinds() == PINNED_CORE_KINDS | PINNED_STRATEGY_KINDS


def test_core_registers_the_runtime_kinds() -> None:
    registry = StreamPartRegistry()
    register_core_stream_parts(registry)
    assert registry.kinds() == PINNED_CORE_KINDS


def test_strategy_registers_the_science_kinds() -> None:
    registry = StreamPartRegistry()
    register_strategy_stream_parts(registry)
    assert registry.kinds() == PINNED_STRATEGY_KINDS


def test_audit_registers_the_start_card() -> None:
    registry = StreamPartRegistry()
    register_audit_stream_parts(registry)
    assert registry.kinds() == PINNED_AUDIT_KINDS


def test_strategist_emits_the_audit_start_card() -> None:
    registry = StreamPartRegistry()
    register = build_strategist_spec().register_stream_parts
    assert register is not None
    register(registry)
    assert registry.kinds() >= PINNED_AUDIT_KINDS


def test_entries_are_ordered_by_schema_name() -> None:
    registry = StreamPartRegistry()
    registry.register("data-zeta", _Payload)
    registry.register("data-alpha", _Payload)
    assert [entry.schema_name for entry in registry.entries()] == ["alpha", "zeta"]


def test_schema_index_model_carries_one_optional_field_per_entry() -> None:
    registry = _full_registry()
    index = registry.schema_index_model()
    assert set(index.model_fields) == PINNED_SCHEMA_NAMES
    assert index().model_dump(exclude_none=True) == {}


def test_openapi_schema_exposes_every_registered_payload() -> None:
    spec = create_app().openapi()
    schemas = spec["components"]["schemas"]
    index = schemas["StreamPartsSchemaIndex"]["properties"]
    registry = _full_registry()
    entries = registry.entries()
    assert {to_camel(entry.schema_name) for entry in entries} <= set(index)
    assert {entry.model.__name__ for entry in entries} <= set(schemas)
