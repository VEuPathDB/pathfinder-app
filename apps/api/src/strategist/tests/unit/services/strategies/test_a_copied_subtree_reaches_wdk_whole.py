from __future__ import annotations

import pytest
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import StrategyStepNode

from strategist.domain.strategy.operations import AddTransformOp, DuplicateStepOp
from strategist.services.strategies.commit import apply_operations_and_commit
from strategist.services.strategies.context import StrategyMutationContext
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    combine,
    install_stub_api,
    leaf,
    session_with,
)

_WDK_IDS = {"step_a": 440537303, "step_b": 440537313, "step_c": 440537323}


def _orthologs(step_id: str, organism: str) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="GenesByOrthologs",
        parameters={"organism": StringValue(value=organism)},
        primary_input=leaf("step_unused"),
    )


async def test_a_round_trip_over_a_copied_combine_reaches_wdk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = install_stub_api(monkeypatch)
    session = session_with(
        combine(
            "step_c",
            leaf("step_a", search_name="GenesWithSignalPeptide"),
            leaf("step_b", search_name="GenesByTransmembraneDomains"),
        ),
        _WDK_IDS,
    )

    result = await apply_operations_and_commit(
        deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
        ops=[
            DuplicateStepOp(
                source_step_id="step_c",
                duplicate_step_id="step_c_copy",
                combine_step_id="step_join",
            ),
            AddTransformOp(
                step=_orthologs("step_to_y", "Plasmodium vivax P01"),
                input_id="step_c_copy",
                mode="before-consumer",
            ),
            AddTransformOp(
                step=_orthologs("step_back", "Plasmodium falciparum 3D7"),
                input_id="step_to_y",
                mode="before-consumer",
            ),
        ],
    )

    assert result.failed_step_ids == []
    assert sorted(api.created_searches()) == [
        "GenesByTransmembraneDomains",
        "GenesWithSignalPeptide",
    ]
    assert [
        call.kwargs["search_name"] for call in api.named("create_transform_step")
    ] == ["GenesByOrthologs", "GenesByOrthologs"]
    assert len(api.combines()) == 2
    join_primary, _, join_operator = api.combines()[-1]
    assert (join_primary, join_operator) == (_WDK_IDS["step_c"], "INTERSECT")
    assert session.graph is not None
    assert session.sync_state is not None
    assert set(session.sync_state.wdk_step_ids) == set(session.graph.steps)
    assert len(session.graph.steps) == 9
