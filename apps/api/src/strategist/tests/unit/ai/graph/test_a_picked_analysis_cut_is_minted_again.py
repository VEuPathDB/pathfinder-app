from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from langgraph.runtime import Runtime
from veupathdb.eda import (
    EdaAnalysisDetail,
    EdaComputation,
    EdaDimensionalityReductionConfig,
    EdaDimensionalityReductionDescriptor,
    EdaForbiddenError,
    EdaNotFoundError,
    EdaServerError,
    EdaVariableSpec,
)
from veupathdb.errors import WDKError
from veupathdb.wdk import WDKAnswer
from veupathdb_mcp.catalog import COMPUTE_QUERY

from strategist.ai.explore.explore_tools import propose_readings
from strategist.ai.graph.apply_row_node import apply_row_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.tools.standalone import _eda_open, _eda_step_cut
from strategist.ai.tools.standalone._eda_open import NO_STUDY_OPEN, open_analysis_of
from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.follow_ups import (
    ANALYSIS_CHANGED,
    ANALYSIS_UNREADABLE,
    BUILD_OPENING,
    SITE_NOT_READ,
    ClickedRow,
    FollowUpRow,
    FollowUpRows,
    RowOutcome,
)
from strategist.domain.strategy.reading_plan import OfferedReading
from strategist.services.experiment import reading_count, variant_comparison
from strategist.services.experiment.reading_count import ProposedReadingDraft
from strategist.tests._support.eda_step_doubles import (
    COUNTS_ENTITY,
    DE_GENES,
    SAMPLE_ENTITY,
    TEMPERATURE_VARIABLE,
    de_analysis,
    de_study,
    sample_filter,
    wire_analysis,
    wire_gene_count,
)
from strategist.tests._support.eda_subset_search_doubles import (
    recorded_eda_definition,
)
from strategist.tests._support.explore_turns import (
    RecordedReports,
    answer_with_ids,
    update_of,
)
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests.unit.ai._single_turns import empty_strategy

_MESSAGE = UUID(int=7)
_NO_COMPARISON = (
    'effect_direction="upOnly" selects a side of a comparison, and the open '
    "analysis holds 0 comparisons. Nothing was written. Call run_eda_compute to "
    "run the comparison, then export with the volcano cut and its effect_direction."
)
_UP = VolcanoCut(
    effect_size_threshold=1.0, significance_threshold=0.05, effect_direction="upOnly"
)


def _serve_the_compute_report(monkeypatch: pytest.MonkeyPatch, genes: int) -> None:
    meta = {
        "totalCount": genes,
        "displayTotalCount": genes,
        "viewTotalCount": genes,
        "displayViewTotalCount": genes,
        "responseCount": genes,
        "recordClassName": "transcript",
        "attributes": [],
        "tables": [],
        "pagination": {"offset": 0, "numRecords": genes},
    }
    answer = WDKAnswer.model_validate({"meta": meta, "records": []})
    ids = [f"PF3D7_{n:07d}" for n in range(genes)]
    served = RecordedReports(answers={COMPUTE_QUERY: answer_with_ids(answer, ids)})
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: served)
    monkeypatch.setattr(
        reading_count, "read_search_definition", recorded_eda_definition
    )


async def _offered(monkeypatch: pytest.MonkeyPatch) -> OfferedReading:
    wire_analysis(
        monkeypatch, de_analysis(filters=[sample_filter()], with_computation=True)
    )
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    _serve_the_compute_report(monkeypatch, 12)
    ctx = lead_run_context(site_id="plasmodb", strategy_session=empty_strategy())
    draft = ProposedReadingDraft.model_validate(
        {
            "title": "Study genes",
            "analysisCut": {"label": "up", "volcano": _UP.model_dump()},
        }
    )
    await propose_readings(ctx, [draft])
    [offered] = ctx.deps.state.domain.offered_readings.values()
    return offered


def _clicked(offered: OfferedReading) -> tuple[PipelineState, FollowUpRow]:
    row = FollowUpRow(
        id="r1",
        label=f"{BUILD_OPENING}{offered.label}",
        kind="build",
        reading=offered.label,
    )
    domain = StrategyDomainState(follow_ups=FollowUpRows().replaced_by([row]))
    domain.offer_reading(offered)
    state = PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        user_message_id=_MESSAGE,
        user_prompt=row.label,
        clicked_row=ClickedRow(row_id=row.id, message_id=_MESSAGE),
        domain=domain,
    )
    return state, row


async def _click(state: PipelineState) -> tuple[str | None, RowOutcome | None]:
    runtime = Runtime(context=turn_runtime(strategy_session=empty_strategy()))
    command = await apply_row_node(state, runtime=runtime)
    domain = update_of(command)["domain"]
    assert isinstance(domain, StrategyDomainState)
    markers = domain.markers_for(_MESSAGE)
    return markers.picked_reading, markers.row_outcome


async def test_an_unchanged_analysis_picks_the_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offered = await _offered(monkeypatch)
    state, _ = _clicked(offered)

    assert await _click(state) == (offered.label, None)


async def test_a_rerun_comparison_is_refused_as_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offered = await _offered(monkeypatch)
    state, row = _clicked(offered)
    wire_analysis(
        monkeypatch,
        de_analysis(
            filters=[sample_filter()],
            with_computation=True,
            group_a=("normal",),
            group_b=("febrile",),
        ),
    )

    assert await _click(state) == (None, RowOutcome.refused(row, ANALYSIS_CHANGED))


async def test_a_changed_filter_is_refused_as_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offered = await _offered(monkeypatch)
    state, row = _clicked(offered)
    normal = sample_filter().model_copy(update={"string_set": ["normal"]})
    wire_analysis(monkeypatch, de_analysis(filters=[normal], with_computation=True))

    assert await _click(state) == (None, RowOutcome.refused(row, ANALYSIS_CHANGED))


async def test_another_open_analysis_is_refused_as_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offered = await _offered(monkeypatch)
    state, row = _clicked(offered)
    other = de_analysis(filters=[sample_filter()], with_computation=True)
    wire_analysis(monkeypatch, other.model_copy(update={"analysis_id": "other"}))

    assert await _click(state) == (None, RowOutcome.refused(row, ANALYSIS_CHANGED))


def _reduction() -> EdaComputation:
    counts = EdaVariableSpec(entity_id=COUNTS_ENTITY, variable_id=TEMPERATURE_VARIABLE)
    return EdaComputation(
        computation_id="pca",
        descriptor=EdaDimensionalityReductionDescriptor(
            configuration=EdaDimensionalityReductionConfig(
                identifier_variable=counts, value_variable=counts
            )
        ),
    )


def _renamed(detail: EdaAnalysisDetail) -> EdaAnalysisDetail:
    return detail.model_copy(update={"display_name": "renamed"})


def _starred(detail: EdaAnalysisDetail) -> EdaAnalysisDetail:
    star = EdaVariableSpec(entity_id=SAMPLE_ENTITY, variable_id=TEMPERATURE_VARIABLE)
    descriptor = detail.descriptor.model_copy(update={"starred_variables": [star]})
    return detail.model_copy(update={"descriptor": descriptor})


def _reduced(detail: EdaAnalysisDetail) -> EdaAnalysisDetail:
    computations = [*detail.descriptor.computations, _reduction()]
    descriptor = detail.descriptor.model_copy(update={"computations": computations})
    return detail.model_copy(update={"descriptor": descriptor})


@pytest.mark.parametrize("edit", [_renamed, _starred, _reduced])
async def test_an_edit_that_keeps_the_genes_picks_the_reading(
    monkeypatch: pytest.MonkeyPatch,
    edit: Callable[[EdaAnalysisDetail], EdaAnalysisDetail],
) -> None:
    offered = await _offered(monkeypatch)
    state, _ = _clicked(offered)
    held = de_analysis(filters=[sample_filter()], with_computation=True)
    wire_analysis(monkeypatch, edit(held))

    assert await _click(state) == (offered.label, None)


async def test_an_analysis_with_no_comparison_refuses_the_row_with_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offered = await _offered(monkeypatch)
    state, row = _clicked(offered)
    wire_analysis(monkeypatch, de_analysis(filters=[sample_filter()]))

    picked, outcome = await _click(state)

    assert picked is None
    assert outcome == RowOutcome.refused(row, _NO_COMPARISON)


async def test_a_thread_with_no_analysis_open_refuses_the_row_with_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offered = await _offered(monkeypatch)
    state, row = _clicked(offered)

    async def _unbound(*, conversation_id: object) -> None:
        del conversation_id

    monkeypatch.setattr(_eda_open, "bound_conversation_analysis", _unbound)
    monkeypatch.setattr(_eda_step_cut, "open_analysis_of", open_analysis_of)

    assert await _click(state) == (None, RowOutcome.refused(row, NO_STUDY_OPEN))


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (EdaNotFoundError("No such analysis", 404), ANALYSIS_UNREADABLE),
        (EdaForbiddenError("Not this account's analysis", 403), ANALYSIS_UNREADABLE),
        (EdaServerError("The EDA service failed", 503), SITE_NOT_READ),
        (WDKError("The EDA service did not answer", status=503), SITE_NOT_READ),
        (OSError("connection reset"), SITE_NOT_READ),
    ],
)
async def test_an_analysis_the_click_cannot_read_refuses_the_row(
    monkeypatch: pytest.MonkeyPatch, failure: Exception, reason: str
) -> None:
    offered = await _offered(monkeypatch)
    state, row = _clicked(offered)

    async def _refused(_site: str, *, analysis_id: str) -> EdaAnalysisDetail:
        del analysis_id
        raise failure

    monkeypatch.setattr(_eda_step_cut, "read_analysis", _refused)

    assert await _click(state) == (None, RowOutcome.refused(row, reason))
