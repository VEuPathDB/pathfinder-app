from __future__ import annotations

from typing import Any

import pytest
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import COMBINE_SEARCH_NAME, CombineOp
from veupathdb.errors import ValidationError
from veupathdb_mcp.catalog import ValidatedParams

from strategist.ai.tools.standalone import eda_step
from strategist.ai.tools.standalone._eda_step_arguments import BesideRoot
from strategist.ai.tools.standalone.stated_typing import (
    StatedAddCombineOp,
    StatedAddLeafOp,
    StatedOperation,
    StatedStepNode,
)
from strategist.ai.tools.standalone.strategy import apply_operations
from strategist.domain.strategy.operations.types import AttachNewRoot
from strategist.domain.strategy.revision import strategy_revision
from strategist.services.strategies import commit_tree
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.eda_step_doubles import (
    bound,
    read_detail,
    wire_gene_count,
)
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.stated import stated_tree

from ._strategy_edit_stubs import (
    StubAPI,
    ctx,
    install_stub_api,
    leaf,
    seed,
    session_with,
)

_REFUSED = (
    "Parameter 'eda_dataset_id' takes a single-pick-vocabulary value, "
    "not a string value."
)
_HELD = {"step_k1": 101}


async def _refuses_every_value(*_args: Any, **_kwargs: Any) -> ValidatedParams:
    raise ValidationError(title="Invalid parameter value", detail=_REFUSED)


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> StubAPI:
    api = install_stub_api(monkeypatch)
    monkeypatch.setattr(commit_tree, "validate_parameters", _refuses_every_value)
    return api


async def test_an_export_the_commit_refuses_answers_with_the_reason(
    monkeypatch: pytest.MonkeyPatch, stub_api: StubAPI
) -> None:
    monkeypatch.setattr(eda_step, "open_analysis", bound)
    monkeypatch.setattr(eda_step, "read_analysis", read_detail)
    wire_gene_count(monkeypatch)
    lead_ctx = lead_run_context(
        user_prompt="export the febrile subset",
        strategy_session=session_with(leaf("step_k1"), _HELD),
    )

    with pytest.raises(ModelRetry) as excinfo:
        await eda_step.export_the_analysis(
            lead_ctx,
            placement=BesideRoot(kind="beside_root", operator=CombineOp.INTERSECT),
        )

    message = str(excinfo.value)
    refused = ensure_sync_state(lead_ctx.deps.runtime.strategy_session)
    (exported,) = refused.wdk_push_errors
    assert (_REFUSED in message, exported in message) == (True, True)
    assert "is not on VEuPathDB" in message
    assert refused.wdk_push_errors == {exported: _REFUSED}
    assert (stub_api.created_searches(), stub_api.combines()) == ([], [])


async def test_a_new_search_the_commit_refuses_answers_with_the_reason(
    stub_api: StubAPI,
) -> None:
    deps = seed(leaf("step_k1"), _HELD)
    graph = deps.strategy_session.graph
    assert graph is not None
    ops: list[StatedOperation] = [
        StatedAddLeafOp(step=stated_tree(leaf("step_new")), attach=AttachNewRoot()),
        StatedAddCombineOp(
            step=StatedStepNode(
                id="step_c2",
                search_name=COMBINE_SEARCH_NAME,
                operator=CombineOp.UNION,
            ),
            left_id="step_k1",
            right_id="step_new",
        ),
    ]

    with pytest.raises(ModelRetry) as excinfo:
        await apply_operations(
            ctx(deps), strategy_revision(graph.to_strategy_ast()), ops
        )

    message = str(excinfo.value)
    assert (_REFUSED in message, "step_new" in message) == (True, True)
    assert ensure_sync_state(deps.strategy_session).wdk_push_errors == {
        "step_new": _REFUSED
    }
    assert stub_api.created_searches() == []
