"""create_eda_step binds a fold cut a requirement states at its log2 when the
compute names its effect size on the log2 scale, so loosening a 2-fold cut to
1.5-fold keeps more genes and never fewer."""

from __future__ import annotations

from typing import Any

import pytest
from veupathdb.eda import EdaVolcanoConfiguration, VolcanoStatsResponse

from strategist.ai.tools.standalone import eda_step
from strategist.ai.tools.standalone._eda_step_arguments import VolcanoCut
from strategist.ai.tools.standalone._eda_step_export import EdaStepCreated
from strategist.domain.log2_scale import Scale
from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    FoldChangeValue,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.eda.compute import retained_summary
from strategist.services.eda.export import exported_analysis
from strategist.tests._support.eda_step_doubles import (
    DE_GENES,
    GENE_FILTER_REQUIREMENT,
    GENE_FILTER_STATED,
    de_analysis,
    de_study,
    gene_filter,
    pushing_commit,
    sample_filter,
    wire_analysis,
    wire_gene_count,
)
from strategist.tests._support.eda_wire import fixture
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned

_LOG2 = "log2(Fold Change)"
_LOOSEN = "loosen the fold change to 1.5-fold"


def _fold(quote: str, scale: Scale) -> Constraint:
    return Constraint(
        kind=ConstraintKind.FOLD_CHANGE,
        requested_value=quote,
        label=quote,
        quote=quote,
        source=ConstraintSource.USER_EXPLICIT,
        value=FoldChangeValue(cut=1.5, scale=scale, direction="up"),
    )


def _analysis(label: str) -> Any:
    return de_analysis(
        filters=[sample_filter(), gene_filter()],
        with_computation=True,
        volcano=EdaVolcanoConfiguration(
            effect_size_threshold=1.0,
            significance_threshold=0.05,
            effect_direction="upOnly",
            effect_size_label=label,
        ),
    )


async def _exported_cut(
    monkeypatch: pytest.MonkeyPatch,
    said: str,
    stated: list[Constraint],
    label: str = _LOG2,
) -> tuple[float | None, float | None, str]:
    session = StrategySession(site_id="plasmodb")
    session.add_graph(StrategyGraph("g1", "Test", "plasmodb"))
    applied: list[Any] = []
    wire_analysis(monkeypatch, eda_step, _analysis(label))
    wire_gene_count(monkeypatch, study=de_study, genes=DE_GENES)
    monkeypatch.setattr(
        eda_step,
        "apply_operations_and_commit",
        pushing_commit(applied, session=session, count=50),
    )
    ctx = lead_run_context(user_prompt=said, strategy_session=session)
    ctx.deps.state.domain.original_request = GENE_FILTER_STATED
    ctx.deps.state.domain.requirements = [GENE_FILTER_REQUIREMENT, *stated]

    answer = await eda_step.create_eda_step(
        ctx,
        volcano=VolcanoCut(
            effect_size_threshold=1.5,
            significance_threshold=0.05,
            effect_direction="upOnly",
        ),
    )

    created = returned(answer, EdaStepCreated)
    written = exported_analysis(AnalysisKind.COMPUTE, applied[0][0].step.parameters)
    assert written is not None
    return (
        written.effect_size_threshold,
        created.effect_size_threshold,
        created.guidance,
    )


async def test_a_stated_fold_is_written_at_its_log2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written, reported, guidance = await _exported_cut(
        monkeypatch, _LOOSEN, [_fold("1.5-fold", "fold")]
    )

    assert (written, reported) == (0.585, 0.585)
    assert "'1.5-fold' is 0.585 on the log2(Fold Change) scale" in guidance


async def test_a_stated_log2_cut_is_written_as_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written, _, guidance = await _exported_cut(
        monkeypatch,
        "use a log2 fold change of 1.5",
        [_fold("log2 fold change of 1.5", "log2")],
    )

    assert (written, "log2(Fold Change) scale" in guidance) == (1.5, False)


async def test_a_fold_only_the_words_write_is_written_as_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written, _, _ = await _exported_cut(monkeypatch, _LOOSEN, [])

    assert written == 1.5


async def test_a_compute_that_names_no_scale_takes_the_number_as_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written, _, _ = await _exported_cut(
        monkeypatch, _LOOSEN, [_fold("1.5-fold", "fold")], label=""
    )

    assert written == 1.5


def test_the_loosened_cut_keeps_more_of_the_recorded_volcano() -> None:
    """On the recorded volcano the up side keeps 33 genes at log2 1, 50 at the
    1.5-fold cut (log2 0.585), and 23 at log2 1.5."""
    statistics = VolcanoStatsResponse.model_validate(fixture("volcano_statistics"))

    kept = [
        retained_summary(
            statistics, effect_size_threshold=cut, significance_threshold=0.05
        ).retained_up
        for cut in (1.0, 0.585, 1.5)
    ]

    assert (statistics.effect_size_label, kept) == (_LOG2, [33, 50, 23])
