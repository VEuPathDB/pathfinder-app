from __future__ import annotations

import pytest
from pydantic_ai import ModelRetry
from veupathdb.domain.parameters import ParamValue
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.single.row_writes import row_operations
from strategist.domain.follow_ups import FollowUpRow
from strategist.tests.unit.ai.tools._binding_paths import (
    Case,
    Outcome,
    refused_outcome,
    serve_reader,
    stated_values,
    step_graph,
    written,
)


async def row_write(
    monkeypatch: pytest.MonkeyPatch, case: Case, child: ParamValue
) -> Outcome:
    serve_reader(monkeypatch)
    row = FollowUpRow(
        id="r1",
        label="Use the Peru isolates",
        kind="change_value",
        target_step_id="step_s",
        target_revision="held",
        parameters=stated_values(case, child),
    )
    try:
        [op] = await row_operations(
            row, step_graph(case, child), None, ResolveContext(site_id="plasmodb")
        )
    except ModelRetry as refusal:
        return refused_outcome(refusal.message)
    return written(child, op.model_dump(mode="python")["parameters"])
