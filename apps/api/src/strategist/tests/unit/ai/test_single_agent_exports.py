from __future__ import annotations

from typing import Any

import pytest

from strategist.ai.tools.standalone import eda_step
from strategist.ai.tools.standalone._eda_step_export import EdaStepCreated
from strategist.tests._support.eda_step_doubles import (
    phenotype_subset,
    pushing_commit,
    wire_analysis,
    wire_gene_count,
)
from strategist.tests._support.eda_subset_search_doubles import (
    serve_plasmodb_subset_searches,
)
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai._single_turns import empty_strategy, single_context

_SUBSET_GENES = 132


async def test_an_export_on_a_single_thread_adds_its_step_and_states_no_spec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = empty_strategy()
    applied: list[Any] = []
    wire_analysis(monkeypatch, eda_step, phenotype_subset())
    wire_gene_count(monkeypatch)
    serve_plasmodb_subset_searches(monkeypatch)
    monkeypatch.setattr(
        eda_step,
        "apply_operations_and_commit",
        pushing_commit(applied, session=session, count=_SUBSET_GENES),
    )
    ctx = single_context(session)

    answer = await eda_step.export_the_analysis(ctx)

    created = returned(answer, EdaStepCreated)
    graph = session.graph
    assert graph is not None
    assert (list(graph.steps), ctx.deps.state.domain.operational_spec) == (
        [created.step_id],
        None,
    )
