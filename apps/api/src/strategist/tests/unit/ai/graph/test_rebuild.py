"""The saved state is rebuilt at the turn's entry, or the turn refuses plainly."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.graph.rebuild import rebuilt_state
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.platform.errors import ConversationFromEarlierBuildError


def _gene_sets_mapping() -> list[dict[str, object]]:
    return [{"id": "gs-1", "name": "kinase hits", "gene_count": 87}]


def _constructed_without_validation(outcome: object) -> PipelineState:
    """The checkpoint serializer's fallback: the state built without validation."""
    stored: dict[str, Any] = {"created_gene_sets": outcome}
    return PipelineState.model_construct(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        domain=StrategyDomainState.model_construct(**stored),
    )


def test_a_record_left_as_a_mapping_is_rebuilt_as_its_model() -> None:
    state = rebuilt_state(_constructed_without_validation(_gene_sets_mapping()))
    assert state.domain.created_gene_sets == [
        CreatedGeneSet(id="gs-1", name="kinase hits", gene_count=87)
    ]


def test_a_value_this_build_cannot_read_ends_the_turn_with_a_sentence() -> None:
    with pytest.raises(ConversationFromEarlierBuildError) as caught:
        rebuilt_state(_constructed_without_validation(5))
    assert "saved by an earlier version of Strategist" in str(caught.value.detail)
    assert "created_gene_sets" in str(caught.value.detail)
